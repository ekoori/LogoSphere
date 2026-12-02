# File: ./backend/app/models/meaning_trail.py
# Description: Model file for handling trust trails (exchange history and trust ratings received by a user)
# Class: MeaningTrail, Likes
# Properties: 
#    [-] user: Refers to the user who the meaning_trail is associated with.
#    [-] exchange_history: List of last 100 exchanges done by the user.
# Methods: 
#    [-] get_meaning_trail(cls, user_id): fetches a complete MeaningTrail of a particular user with all associated like counts and stores it into rtansaction_history.
#    [-] add_gratitude_comment(cls, exchange_id, gratitude_comment): Adds a gratitude_comment to a exchange
#    [-] add_user_comment(cls, user_comment): Adds a user_comment to a gratitude comment.
#    [-] add_other_comment(cls, other_user_id, other_comment): Adds an other_comment
#    [-] set_status(cls, exchange_id, status): Change status of a exchange

# Features:
#    [-] Users can view their history of exchanges and the corresponding trust ratings received.
#    [-] User can grade other user's exchanges (trust scores, feedbacks etc.) in form of entries in their MeaningTrail.
#    [-] Users can receive trust/gratitude entries from other users in the form of textual comments.

from cassandra.cqlengine import columns
from cassandra.cqlengine.models import Model
from cassandra.cqlengine import connection
from cassandra.cqlengine.management import sync_table
import uuid
import json
import os
import time
from uuid import UUID
from datetime import datetime

# One shared driver session for the whole app (see app/db.py); cqlengine is
# registered against it there too.
from app.db import session as _raw_session
from app.utils import ai_pictures, image_store

# Short-lived cache of the {user_id: display name} map. Every meaning-trail read
# needs it to resolve counterparts, and it changes only when a user registers or
# renames — so a brief TTL avoids a full `users` scan on every request while
# staying fresh enough (a newly registered user shows within TTL seconds).
_NAME_MAP_TTL = 30.0
_name_map_cache = {'data': None, 'ts': 0.0}
# Parallel {entity_id: 'sphere'|'alliance'|'project'} map so the exchange view
# can tell whether a participant is a person or a group (and link accordingly).
_kind_map_cache = {'data': None, 'ts': 0.0}


# Comment types that can be liked on an exchange. 'exchange' is the card itself;
# the others correspond to the three comment slots on a MeaningTrail row.
LIKE_TYPES = ('exchange', 'gratitude', 'user', 'other')


def own_like_targets(row, viewer_id, is_initiator=False, is_other=False):
    """The parts of an exchange that are the viewer's own, so not theirs to
    appreciate: the exchange itself for either side, the initiator's note
    ('user') for the initiating side, the receipt ('gratitude') for the
    receiving side, an acknowledgement ('other') for whoever wrote it.

    `row` is an exchange dict (to_dict); a side is its person or group and the
    person who acted for it. is_initiator / is_other (from get_for_view) add
    the managers of a group side, where they're known."""
    viewer = str(viewer_id or '')
    if not viewer:
        return set()

    def side(*keys):
        return {str(row.get(k)) for k in keys if row.get(k)}

    own = set()
    if is_initiator or viewer in side('user_id', 'initiator_acting_user_id'):
        own |= {'exchange', 'user'}
    if is_other or viewer in side('other_user_id', 'recipient_acting_user_id'):
        own |= {'exchange', 'gratitude'}
    if str(row.get('other_comment_author_id') or '') == viewer:
        own.add('other')
    return own


class Likes(Model):
    """Per-user like rows, scoped to an exchange + comment_type.

    A row's existence means that user liked that target. The like count is
    COUNT(*) over the (exchange_id, comment_type) partition — Cassandra cannot
    store a live counter alongside the meaning_trail columns, so this companion
    table is the idiomatic way to model likes for that page.
    """
    __keyspace__ = 'logosphere'
    __table_name__ = 'likes'

    exchange_id = columns.UUID(partition_key=True)
    comment_type = columns.Text(partition_key=True)
    user_id = columns.UUID(primary_key=True)

    @classmethod
    def count(cls, exchange_id, comment_type):
        try:
            return cls.objects(exchange_id=UUID(str(exchange_id)),
                               comment_type=comment_type).count()
        except Exception as e:
            print(f"Error counting likes: {e}")
            return 0

    @classmethod
    def is_liked_by(cls, exchange_id, comment_type, user_id):
        """True if this user has liked (exchange_id, comment_type). Full-PK lookup."""
        try:
            return cls.objects(exchange_id=UUID(str(exchange_id)),
                               comment_type=comment_type,
                               user_id=UUID(str(user_id))).count() > 0
        except Exception as e:
            print(f"Error checking like: {e}")
            return False

    @classmethod
    def toggle(cls, exchange_id, comment_type, user_id):
        """Add the like if absent, remove it if present.
        Returns (liked: bool, count: int)."""
        ex = UUID(str(exchange_id))
        uid = UUID(str(user_id))
        if cls.is_liked_by(ex, comment_type, uid):
            cls.objects(exchange_id=ex, comment_type=comment_type, user_id=uid).delete()
            liked = False
        else:
            cls.create(exchange_id=ex, comment_type=comment_type, user_id=uid)
            liked = True
        return liked, cls.count(ex, comment_type)

    @classmethod
    def likers(cls, exchange_id, comment_type, limit=50):
        """Who appreciated this - as people, not a number (a bare count is the
        kind of thin proxy the platform argues against)."""
        try:
            ids = [r.user_id for r in cls.objects(exchange_id=UUID(str(exchange_id)),
                                                  comment_type=comment_type).limit(limit)]
        except Exception as e:
            print(f"Error listing likers: {e}")
            return []
        from app.utils.names import resolve_user_names
        names = resolve_user_names(ids)
        return [{'id': str(i), 'name': names.get(i, 'Member')} for i in ids]

    @classmethod
    def summary_for_exchange(cls, exchange_id, user_id=None, own=()):
        """Return {comment_type: {'count': n, 'liked': bool, 'by': [{id,name}],
        'own': bool}} - `own` (see own_like_targets) marks what the viewer
        made, which the apps offer no like button for."""
        out = {}
        for ct in LIKE_TYPES:
            liked = cls.is_liked_by(exchange_id, ct, user_id) if user_id else False
            by = cls.likers(exchange_id, ct)
            out[ct] = {'count': len(by), 'liked': liked, 'by': by, 'own': ct in own}
        return out




# Columns no read loads unless it serves them (get_image).
_NO_BLOB = ['exchange_image']


def _started(row):
    """Sort key for trails: when the exchange began (undated rows last)."""
    return row.project_start_timestamp or datetime.min


class MeaningTrail(Model):
    """One exchange, in its initiator's partition."""
    __keyspace__ = 'logosphere'
    __table_name__ = 'meaning_trail'

    # Columns added after the table was made, before anything reads the model.
    DDL = ('ALTER TABLE meaning_trail ADD IF NOT EXISTS effort_hours float',
           'ALTER TABLE meaning_trail ADD IF NOT EXISTS take_part_id uuid',
           # Which partition an exchange is in: rows are keyed (initiator, exchange), so by id alone
           # they could only be found by reading every partition.
           'CREATE TABLE IF NOT EXISTS exchanges_by_id (exchange_id uuid PRIMARY KEY, user_id uuid)')

    @classmethod
    def ensure_columns(cls):
        from app.db import session
        for statement in cls.DDL:
            session.execute(statement)

    user_id = columns.UUID(primary_key=True)
    exchange_id = columns.UUID(primary_key=True, clustering_order='DESC')
    other_user_id = columns.UUID()
    other_user_name = columns.Text()
    exchange_description = columns.Text()
    exchange_status = columns.Text()
    project_id = columns.UUID()
    project_name = columns.Text()
    project_start_timestamp = columns.DateTime()
    gratitude_comment = columns.Text()
    gratitude_comment_id = columns.UUID()
    gratitude_comment_timestamp = columns.DateTime()
    gratitude_comment_cards = columns.Text()
    user_comment = columns.Text()
    user_comment_id = columns.UUID()
    user_comment_timestamp = columns.DateTime()
    user_comment_cards = columns.Text()
    other_comment = columns.Text()
    other_comment_id = columns.UUID()
    other_comment_author_id = columns.UUID()
    other_comment_author_name = columns.Text()
    other_comment_timestamp = columns.DateTime()
    other_comment_cards = columns.Text()
    # One extra, lower-key note each side may leave once both have receipted.
    initiator_comment = columns.Text()
    initiator_comment_timestamp = columns.DateTime()
    recipient_comment = columns.Text()
    recipient_comment_timestamp = columns.DateTime()
    # When the initiator is an entity (sphere/alliance/project), the human who
    # acted on its behalf — "Joe on behalf of <Entity>".
    initiator_acting_user_id = columns.UUID()
    initiator_acting_user_name = columns.Text()
    # Symmetric pair for the recipient side: when an opening was accepted on
    # behalf of an alliance/project, the human who accepted for it.
    recipient_acting_user_id = columns.UUID()
    recipient_acting_user_name = columns.Text()
    # Editable details (inherited from the opening, changeable until finished).
    exchange_long_description = columns.Text()
    exchange_image = columns.Blob()
    exchange_image_object = columns.Text()     # its key in the bucket (app/utils/image_store)
    # Whether exchange_image is set. Reads never load the blob itself (see
    # _NO_BLOB): exchanges copy their opening's banner, so every trail row
    # used to drag megabytes through the driver - enough to stall the
    # connection until its heartbeat declared it dead.
    has_image = columns.Boolean()
    # Structured context on the recipient's receipt (Time / Effort / Care / ...).
    gratitude_comment_context = columns.Text()
    # The opening this exchange was created from (for a "created from" link).
    source_service_id = columns.UUID()
    # Per-stage transition timestamps (Initiated = project_start_timestamp).
    in_progress_at = columns.DateTime()
    finished_at = columns.DateTime()
    receipted_at = columns.DateTime()
    # The receipt names the value card(s) it expressed - by id, so it points at
    # the exact (versioned) wording - and which of Frankl's three kinds of
    # meaning it was. gratitude_comment_cards keeps the display snapshot.
    gratitude_card_ids = columns.List(columns.UUID)
    gratitude_frankl_mode = columns.Text()
    # About how long the help took, in hours, as the receipt's writer put it. Optional; never totalled.
    effort_hours = columns.Float()
    # The taking-part it came from: its requirement ticks (app/utils/requirements.py).
    take_part_id = columns.UUID()

    @classmethod
    def create_for_opening(cls, initiator_id, other_user_id, other_user_name, description,
                           project_name=None, acting_user_id=None, acting_user_name=None,
                           long_description=None, image=None,
                           recipient_acting_user_id=None, recipient_acting_user_name=None,
                           source_service_id=None, image_object=None, take_part_id=None):
        """Create a fully-populated Exchange row when an Opening is accepted.
        initiator_id is the opening's provider; other_user_id is the accepter.
        acting_user_* names the human when the provider is an entity;
        recipient_acting_user_* names the human when the accepter is an entity.
        source_service_id links back to the opening. The exchange inherits the
        opening's long description and banner image."""
        try:
            exchange_id = uuid.uuid4()
            obj, blob = (image_object, None) if image_object else image_store.store(image, 'banner')
            cls.create(
                user_id=UUID(str(initiator_id)),
                exchange_id=exchange_id,
                other_user_id=UUID(str(other_user_id)),
                other_user_name=other_user_name,
                exchange_description=description,
                exchange_long_description=long_description,
                exchange_image=blob,
                exchange_image_object=obj,
                has_image=bool(obj or blob),
                exchange_status='Initiated',
                project_name=project_name,
                project_start_timestamp=datetime.utcnow(),
                initiator_acting_user_id=UUID(str(acting_user_id)) if acting_user_id else None,
                initiator_acting_user_name=acting_user_name,
                recipient_acting_user_id=UUID(str(recipient_acting_user_id)) if recipient_acting_user_id else None,
                recipient_acting_user_name=recipient_acting_user_name,
                source_service_id=UUID(str(source_service_id)) if source_service_id else None,
                take_part_id=UUID(str(take_part_id)) if take_part_id else None,
            )
            cls.remember(exchange_id, initiator_id)
            return exchange_id
        except Exception as e:
            import logging as _logging
            _logging.getLogger(__name__).exception(f"Error creating exchange from opening: {e}")
            return None

    def to_dict(self):
        def _uuid(v):
            return str(v) if v is not None else None

        def _dt(v):
            return v.isoformat() if v is not None else None

        def _cards(v):
            if not v:
                return []
            try:
                return json.loads(v)
            except Exception:
                return []

        return {
            'user_id': _uuid(self.user_id),
            'exchange_id': _uuid(self.exchange_id),
            'other_user_id': _uuid(self.other_user_id),
            'other_user_name': self.other_user_name,
            'exchange_description': self.exchange_description,
            'exchange_status': self.exchange_status,
            'project_id': _uuid(self.project_id),
            'project_name': self.project_name,
            'project_start_timestamp': _dt(self.project_start_timestamp),
            'gratitude_comment': self.gratitude_comment,
            'gratitude_comment_id': _uuid(self.gratitude_comment_id),
            'gratitude_comment_timestamp': _dt(self.gratitude_comment_timestamp),
            'gratitude_comment_cards': _cards(self.gratitude_comment_cards),
            'gratitude_card_ids': [str(c) for c in (self.gratitude_card_ids or [])],
            'gratitude_frankl_mode': self.gratitude_frankl_mode,
            'effort_hours': self.effort_hours,
            'take_part_id': _uuid(self.take_part_id),
            'user_comment': self.user_comment,
            'user_comment_id': _uuid(self.user_comment_id),
            'user_comment_timestamp': _dt(self.user_comment_timestamp),
            'user_comment_cards': _cards(self.user_comment_cards),
            'other_comment': self.other_comment,
            'other_comment_id': _uuid(self.other_comment_id),
            'other_comment_author_id': _uuid(self.other_comment_author_id),
            'other_comment_author_name': self.other_comment_author_name,
            'other_comment_timestamp': _dt(self.other_comment_timestamp),
            'other_comment_cards': _cards(self.other_comment_cards),
            'initiator_comment': self.initiator_comment,
            'initiator_comment_timestamp': _dt(self.initiator_comment_timestamp),
            'recipient_comment': self.recipient_comment,
            'recipient_comment_timestamp': _dt(self.recipient_comment_timestamp),
            'initiator_acting_user_id': _uuid(self.initiator_acting_user_id),
            'initiator_acting_user_name': self.initiator_acting_user_name,
            'recipient_acting_user_id': _uuid(self.recipient_acting_user_id),
            'recipient_acting_user_name': self.recipient_acting_user_name,
            'source_service_id': _uuid(self.source_service_id),
            'in_progress_at': _dt(self.in_progress_at),
            'finished_at': _dt(self.finished_at),
            'receipted_at': _dt(self.receipted_at),
            'exchange_long_description': self.exchange_long_description,
            'gratitude_comment_context': self.gratitude_comment_context,
            # Image bytes are served separately via /api/exchange/<id>/image to
            # keep the (potentially large) blob out of trail-list payloads.
            'has_image': bool(self.has_image),
        }


    @staticmethod
    def _name_map():
        """{user_id: display name} for resolving the counterpart in an exchange.
        Cached for _NAME_MAP_TTL seconds to avoid a full `users` scan per read."""
        now = time.time()
        if _name_map_cache['data'] is not None and (now - _name_map_cache['ts']) < _NAME_MAP_TTL:
            return _name_map_cache['data']
        try:
            out = {}
            for u in _raw_session.execute("SELECT user_id, name, surname FROM users"):
                full = f"{u.name or ''} {getattr(u, 'surname', '') or ''}".strip()
                out[u.user_id] = full or 'A member'
            # Entities can be an exchange's initiator too (an opening posted on
            # behalf of a sphere/alliance/project), so resolve their ids to names.
            for s in _raw_session.execute("SELECT sphere_id, name FROM spheres"):
                if s.name:
                    out[s.sphere_id] = s.name
            for a in _raw_session.execute("SELECT alliance_id, name FROM alliances"):
                if a.name:
                    out[a.alliance_id] = a.name
            for p in _raw_session.execute("SELECT project_id, name FROM projects"):
                if p.name:
                    out[p.project_id] = p.name
            _name_map_cache['data'] = out
            _name_map_cache['ts'] = now
            return out
        except Exception as e:
            print(f"Error building name map: {e}")
            return _name_map_cache['data'] or {}

    @staticmethod
    def _kind_map():
        """{entity_id: 'sphere'|'alliance'|'project'} — anything not present is a
        person. Lets the exchange view link a participant to the right page and
        show whether the counterpart is a group. Cached like _name_map."""
        now = time.time()
        if _kind_map_cache['data'] is not None and (now - _kind_map_cache['ts']) < _NAME_MAP_TTL:
            return _kind_map_cache['data']
        try:
            out = {}
            for s in _raw_session.execute("SELECT sphere_id FROM spheres"):
                out[s.sphere_id] = 'sphere'
            for a in _raw_session.execute("SELECT alliance_id FROM alliances"):
                out[a.alliance_id] = 'alliance'
            for p in _raw_session.execute("SELECT project_id FROM projects"):
                out[p.project_id] = 'project'
            _kind_map_cache['data'] = out
            _kind_map_cache['ts'] = now
            return out
        except Exception as e:
            print(f"Error building kind map: {e}")
            return _kind_map_cache['data'] or {}

    @staticmethod
    def _add_kinds(d, kmap):
        """Tag each side of the exchange with the counterpart's kind
        (user/sphere/alliance/project) so the client links to the right page."""
        d['initiator_kind'] = kmap.get(UUID(d['user_id']), 'user') if d.get('user_id') else 'user'
        d['other_kind'] = kmap.get(UUID(d['other_user_id']), 'user') if d.get('other_user_id') else 'user'
        return d

    @classmethod
    def _enrich(cls, row, target_id, viewer_id, names, kinds=None):
        """Row → dict with like summary and both-sides perspective fields."""
        d = row.to_dict()
        from app.models.acknowledgement import Acknowledgement
        from app.utils import timeline
        acks = Acknowledgement.on(row.exchange_id)
        first = acks[-1] if acks else None
        if first:
            # Apps from before there could be many read the first in this slot.
            d.update(other_comment=first.body, other_comment_id=str(first.ack_id),
                     other_comment_author_id=str(first.author_id) if first.author_id else None,
                     other_comment_author_name=names.get(first.author_id) or first.author_name,
                     other_comment_timestamp=first.created_at.isoformat(), other_comment_cards=first.cards)
        d['likes'] = Likes.summary_for_exchange(row.exchange_id, viewer_id, own=own_like_targets(d, viewer_id))
        if first:
            d['likes']['other'] = first.likes(viewer_id)
        lit, kept = timeline.highlights(acks), timeline.shown(acks) if acks else set()
        d['acknowledgements'] = [
            {**a.to_dict(viewer_id, names=names, highlighted=a.ack_id in lit), 'shown': a.ack_id in kept}
            for a in acks]
        d['initiator_id'] = str(row.user_id) if row.user_id else None
        d['initiator_name'] = names.get(row.user_id, 'A member')
        # Perspective is relative to whose trail this is (target_id).
        d['viewer_is_initiator'] = str(row.user_id) == str(target_id)
        from app.utils.demo import exchange_is_demo, is_agent
        d['is_demo'] = exchange_is_demo(row)
        # Evidence: an AI picture shows only where AI evidence may be.
        from app.utils import evidence
        may_show, d['image_is_ai'] = evidence.picture_state(row, row.exchange_image_object)
        d['has_image'] = d['has_image'] and may_show
        d['initiator_is_agent'] = is_agent(getattr(row, 'initiator_acting_user_id', None) or row.user_id)
        d['other_is_agent'] = is_agent(getattr(row, 'recipient_acting_user_id', None) or row.other_user_id)
        if kinds is not None:
            cls._add_kinds(d, kinds)
        return d

    @classmethod
    def initiator_of(cls, exchange_id):
        """The partition an exchange's row is in (exchanges_by_id); None when there is no such exchange."""
        try:
            key = UUID(str(exchange_id))
        except (ValueError, TypeError, AttributeError):
            return None
        found = _raw_session.execute('SELECT user_id FROM exchanges_by_id WHERE exchange_id = %s', [key]).one()
        return found.user_id if found else None

    @classmethod
    def row_of(cls, exchange_id, with_image=False):
        """One exchange's row, or None: a lookup and a point read, never a scan."""
        initiator = cls.initiator_of(exchange_id)
        if initiator is None:
            return None
        found = cls.objects(user_id=initiator, exchange_id=UUID(str(exchange_id)))
        rows = list(found if with_image else found.defer(_NO_BLOB))
        return rows[0] if rows else None

    @classmethod
    def remember(cls, exchange_id, initiator_id):
        _raw_session.execute('INSERT INTO exchanges_by_id (exchange_id, user_id) VALUES (%s, %s)',
                             [UUID(str(exchange_id)), UUID(str(initiator_id))])

    @classmethod
    def repair_lookup(cls):
        """exchanges_by_id checked against meaning_trail: what start-up does."""
        present = {r.exchange_id: r.user_id for r in _raw_session.execute('SELECT user_id, exchange_id FROM meaning_trail')}
        known = {r.exchange_id: r.user_id for r in _raw_session.execute('SELECT exchange_id, user_id FROM exchanges_by_id')}
        for exchange_id, initiator in present.items():
            if known.get(exchange_id) != initiator:
                cls.remember(exchange_id, initiator)
        for exchange_id in set(known) - set(present):
            _raw_session.execute('DELETE FROM exchanges_by_id WHERE exchange_id = %s', [exchange_id])

    @classmethod
    def every_row(cls):
        return list(cls.objects.all().limit(None).defer(_NO_BLOB))

    @classmethod
    def rows_of_party(cls, party_id):
        """The exchanges someone is either side of."""
        party = UUID(str(party_id))
        rows = list(cls.objects(user_id=party).limit(None).defer(_NO_BLOB))
        rows += list(cls.objects(other_user_id=party).limit(None).allow_filtering().defer(_NO_BLOB))
        return list({r.exchange_id: r for r in rows}.values())

    @classmethod
    def get_meaning_trail(cls, user_id, viewer_id=None):
        """Fetch a user's exchanges — both the ones they initiated and the ones
        where they are the other participant, so an exchange shows up in both
        parties' trails. `viewer_id` drives the "liked by me" flags."""
        try:
            target = UUID(str(user_id))
            names, kinds = cls._name_map(), cls._kind_map()
            seen, meaning_trail = set(), []
            # Rows where the user is the initiator (efficient — partition key).
            owned = list(cls.objects(user_id=target).defer(_NO_BLOB))
            # Rows where the user is the other participant (secondary index).
            other = list(cls.objects(other_user_id=target).allow_filtering().defer(_NO_BLOB))
            # Newest first. Without this the trail read as "what I started,
            # then what others started with me", each in id order.
            for row in sorted(owned + other, key=_started, reverse=True):
                if row.exchange_id in seen:
                    continue
                seen.add(row.exchange_id)
                meaning_trail.append(cls._enrich(row, user_id, viewer_id, names, kinds))
            return meaning_trail
        except Exception as e:
            from app.db import is_unavailable
            if is_unavailable(e):
                raise       # the route answers 503, not "not found"
            print(f"Error occurred while fetching trust trail: {str(e)}")
            return None

    @classmethod
    def get_by_project_id(cls, project_id, viewer_id=None):
        """All exchanges tagged with this project, from any initiator — used to
        build a project's own (aggregate, multi-person) Meaning Trail. Unlike
        get_meaning_trail, perspective is always relative to each row's own
        initiator (not a single trail owner), so the frontend decides per row
        whether the actual viewer happens to be that initiator.

        viewer_id drives the "liked by me" flags — it must be the *actual*
        viewer, not the row's initiator; otherwise a user who already liked an
        exchange sees it as un-liked here and clicking toggles their like off
        (making the count appear to drop)."""
        try:
            pid = UUID(str(project_id))
            rows = sorted(cls.objects.filter(project_id=pid).allow_filtering().defer(_NO_BLOB),
                          key=_started, reverse=True)
            names, kinds = cls._name_map(), cls._kind_map()
            return [cls._enrich(row, row.user_id, viewer_id, names, kinds) for row in rows]
        except Exception as e:
            print(f"Error fetching exchanges by project: {e}")
            return []

    @staticmethod
    def _viewer_on_side(side_id, acting_user_id, viewer_id):
        """Whether `viewer_id` counts as a given side of an exchange. True if
        they are that side directly, the human who acted for it when the side
        is an entity, or a current manager of that entity — so acting on behalf
        of an alliance/project (posting or accepting) grants the human the
        participant powers (receipts, notes) for that side."""
        if side_id is None:
            return False
        if str(side_id) == str(viewer_id):
            return True
        if acting_user_id and str(acting_user_id) == str(viewer_id):
            return True
        from app.utils.permissions import can_manage_entity
        # The entity's own managers only: the platform-admin override made an
        # admin every exchange's other side - even a person's - so an admin
        # could write someone else's receipt (their endorsed record) for them.
        return can_manage_entity(side_id, viewer_id, include_platform_admin=False)

    @classmethod
    def get_for_view(cls, exchange_id, viewer_id):
        """Return (exchange_dict, is_initiator, is_other) for ANY authenticated
        viewer — participants and onlookers alike (onlookers may acknowledge).
        Returns (None, False, False) if the exchange doesn't exist."""
        try:
            tx = UUID(str(exchange_id))
            row = cls.row_of(tx)
            if row is None:
                return None, False, False
            names = cls._name_map()
            d = cls._enrich(row, viewer_id, viewer_id, names, cls._kind_map())
            is_initiator = cls._viewer_on_side(row.user_id, row.initiator_acting_user_id, viewer_id)
            is_other = cls._viewer_on_side(row.other_user_id, row.recipient_acting_user_id, viewer_id)
            # A group side's managers are known here: their side's parts are theirs too.
            own = own_like_targets(d, viewer_id, is_initiator, is_other)
            for ct, summary in (d.get('likes') or {}).items():
                summary['own'] = ct in own
            # An exchange's trail is both sides': they highlight, and may remove.
            from app.utils.permissions import is_platform_admin
            owner = is_initiator or is_other
            moderator = is_platform_admin(viewer_id)
            for ack in d['acknowledgements']:
                ack['can_highlight'] = owner
                ack['can_remove'] = ack['can_remove'] or owner or moderator
            return d, is_initiator, is_other
        except Exception as e:
            print(f"Error getting exchange for view: {e}")
            return None, False, False

    @classmethod
    def add_gratitude_comment(cls, exchange_id, gratitude_comment):
        try:
            exchange = cls.objects(exchange_id=exchange_id).get()
            exchange.update(gratitude_comment=gratitude_comment)
        except Exception as e:
            print(f"Error occurred while adding a gratitude comment: {e}")

    @classmethod
    def add_user_comment(cls, exchange_id, user_comment):
        try:
            exchange = cls.objects(exchange_id=exchange_id).get()
            exchange.update(user_comment=user_comment)
        except Exception as e:
            print(f"Error occurred while adding a user comment: {e}")

    @classmethod
    def add_other_comment(cls, exchange_id, other_user_id, other_comment):
        try:
            exchange = cls.objects(exchange_id=exchange_id).get()
            exchange.update(other_comment_author_id=other_user_id, other_comment=other_comment)
        except Exception as e:
            print(f"Error occurred while adding an other comment: {e}")

    @classmethod
    def set_status(cls, exchange_id, status):
        try:
            exchange = cls.objects(exchange_id=exchange_id).get()
            fields = {'exchange_status': status}
            # Stamp when each tracked stage was reached, so the progress bar can
            # show the transition date. Only set the first time each is reached.
            col = {'In Progress': 'in_progress_at', 'Finished': 'finished_at',
                   'Receipted': 'receipted_at'}.get(status)
            if col and getattr(exchange, col, None) is None:
                fields[col] = datetime.utcnow()
            exchange.update(**fields)
        except Exception as e:
            print(f"Error occurred while setting the exchange status: {e}")

    @classmethod
    def get_by_id(cls, exchange_id, current_user_id):
        """Return (exchange_dict, is_initiator) or (None, None) if not a participant."""
        import traceback
        try:
            tx_uuid = UUID(str(exchange_id))
            user_uuid = UUID(str(current_user_id))

            names, kinds = cls._name_map(), cls._kind_map()
            # Efficient path: current user is the initiator (full PK lookup)
            rows = list(cls.objects(user_id=user_uuid, exchange_id=tx_uuid).defer(_NO_BLOB))
            if rows:
                return cls._enrich(rows[0], user_uuid, user_uuid, names, kinds), True

            # Otherwise: whoever is (or acts for / manages) either side.
            found = cls.row_of(tx_uuid)
            all_rows = [found] if found else []
            for row in all_rows:
                if cls._viewer_on_side(row.user_id, row.initiator_acting_user_id, user_uuid):
                    return cls._enrich(row, user_uuid, user_uuid, names, kinds), True
                if cls._viewer_on_side(row.other_user_id, row.recipient_acting_user_id, user_uuid):
                    return cls._enrich(row, user_uuid, user_uuid, names, kinds), False

            return None, None
        except Exception as e:
            print(f"Error getting exchange by id: {e}")
            print(traceback.format_exc())
            return None, None

    @classmethod
    def exists(cls, exchange_id):
        """True if this exchange exists: a lookup and a point read."""
        try:
            return cls.row_of(exchange_id) is not None
        except Exception as e:
            print(f"Error checking exchange existence: {e}")
            return False

    @classmethod
    def get_completion_signal(cls, exchange_id, initiator_id):
        """Best-available timestamp for "this exchange looks completed" — used
        to aggregate a perpetual opening's 'Completed (multiple)' date.
        meaning_trail has no dedicated "became Finished" column, so this
        approximates using the latest comment timestamp once the exchange has
        reached a finished/receipted status. Returns None if not completed.

        `initiator_id` is the exchange's initiator (the opening's provider), which
        together with `exchange_id` is the full primary key — a single-partition
        point read, so this avoids the previous allow_filtering multi-partition
        scan (this runs per confirmed acceptance inside the openings list)."""
        try:
            rows = list(cls.objects(
                user_id=UUID(str(initiator_id)), exchange_id=UUID(str(exchange_id))).defer(_NO_BLOB))
            if not rows:
                return None
            row = rows[0]
            if row.exchange_status not in ('Finished', 'Receipted', 'Additional Comments Added'):
                return None
            candidates = [row.gratitude_comment_timestamp, row.user_comment_timestamp,
                          row.project_start_timestamp]
            candidates = [c for c in candidates if c]
            return max(candidates) if candidates else None
        except Exception as e:
            print(f"Error getting completion signal: {e}")
            return None

    @classmethod
    def is_finished(cls, exchange_id):
        """Finished = both sides have receipted (recipient's gratitude + the
        initiator's note). After this the exchange is immutable."""
        try:
            r = cls.row_of(exchange_id)
            if r is None:
                return False
            return bool(r.gratitude_comment and r.user_comment)
        except Exception as e:
            print(f"Error checking finished: {e}")
            return False

    @classmethod
    def edit_details(cls, initiator_id, exchange_id, title=None, long_description=None, image=None):
        """Edit the exchange's title / description / image on the initiator's row
        (the single stored row). Callers enforce the not-finished rule."""
        try:
            rows = list(cls.objects(
                user_id=UUID(str(initiator_id)), exchange_id=UUID(str(exchange_id))).defer(_NO_BLOB))
            if not rows:
                return False
            fields = {}
            if title is not None:
                fields['exchange_description'] = title
            if long_description is not None:
                fields['exchange_long_description'] = long_description
            if image is not None:
                obj, blob = image_store.store(image, 'banner')
                ai_pictures.note_upload(image, obj)
                fields['exchange_image'] = blob
                fields['exchange_image_object'] = obj
                fields['has_image'] = bool(obj or blob)
            if fields:
                rows[0].update(**fields)
            return True
        except Exception as e:
            print(f"Error editing exchange: {e}")
            return False

    @classmethod
    def get_image(cls, exchange_id):
        """Raw banner-image bytes for an exchange (served via an endpoint)."""
        try:
            row = cls.row_of(exchange_id, with_image=True)
            if row is None:
                return None
            return image_store.fetch(row.exchange_image_object, row.exchange_image)
        except Exception as e:
            print(f"Error getting exchange image: {e}")
            return None

    @classmethod
    def set_receipt_photos(cls, exchange_id, images):
        """Store up to 3 receipt photos (replacing any existing) in the
        receipt_photos companion table, keyed by (exchange_id, idx)."""
        ex = UUID(str(exchange_id))
        try:
            _raw_session.execute("DELETE FROM receipt_photos WHERE exchange_id = %s", [ex])
            for i, img in enumerate((images or [])[:3]):
                obj, blob = image_store.store(img, 'photo')
                ai_pictures.note_upload(img, obj)
                _raw_session.execute(
                    "INSERT INTO receipt_photos (exchange_id, idx, image, image_object) VALUES (%s, %s, %s, %s)",
                    [ex, i, blob, obj])
            return True
        except Exception as e:
            print(f"Error storing receipt photos: {e}")
            return False

    @classmethod
    def receipt_photo_count(cls, exchange_id):
        try:
            rows = _raw_session.execute(
                "SELECT idx FROM receipt_photos WHERE exchange_id = %s", [UUID(str(exchange_id))])
            return len(list(rows))
        except Exception as e:
            print(f"Error counting receipt photos: {e}")
            return 0

    @classmethod
    def get_receipt_photo(cls, exchange_id, idx):
        try:
            row = _raw_session.execute(
                "SELECT image, image_object FROM receipt_photos WHERE exchange_id = %s AND idx = %s",
                [UUID(str(exchange_id)), int(idx)]).one()
            return image_store.fetch(row.image_object, row.image) if row else None
        except Exception as e:
            print(f"Error getting receipt photo: {e}")
            return None

    @classmethod
    def set_status_for(cls, initiator_user_id, exchange_id, status):
        """Update status using the full PK (initiator_user_id + exchange_id),
        stamping the per-stage transition timestamp the first time each tracked
        stage is reached (so the progress bar can show when it happened)."""
        try:
            rows = list(cls.objects(
                user_id=UUID(str(initiator_user_id)),
                exchange_id=UUID(str(exchange_id))
            ).defer(_NO_BLOB))
            if rows:
                row = rows[0]
                fields = {'exchange_status': status}
                col = {'In Progress': 'in_progress_at', 'Finished': 'finished_at',
                       'Receipted': 'receipted_at'}.get(status)
                if col and getattr(row, col, None) is None:
                    fields[col] = datetime.utcnow()
                row.update(**fields)
                return True
            return False
        except Exception as e:
            print(f"Error setting status: {e}")
            return False

    @classmethod
    def add_followup_for(cls, initiator_user_id, exchange_id, side, text):
        """Store the one lower-key follow-up note a participant may leave after
        both sides have receipted. `side` is 'initiator' or 'recipient'.
        Returns 'ok' | 'exists' | 'not_ready' | False."""
        try:
            rows = list(cls.objects(
                user_id=UUID(str(initiator_user_id)),
                exchange_id=UUID(str(exchange_id))
            ).defer(_NO_BLOB))
            if not rows:
                return False
            row = rows[0]
            # Both receipts must be in first.
            if not (row.gratitude_comment and row.user_comment):
                return 'not_ready'
            now = datetime.utcnow()
            if side == 'initiator':
                if row.initiator_comment:
                    return 'exists'
                row.update(initiator_comment=text, initiator_comment_timestamp=now)
            elif side == 'recipient':
                if row.recipient_comment:
                    return 'exists'
                row.update(recipient_comment=text, recipient_comment_timestamp=now)
            else:
                return False
            return 'ok'
        except Exception as e:
            print(f"Error adding follow-up comment: {e}")
            return False

    @classmethod
    def add_comment_for(cls, initiator_user_id, exchange_id, comment_type, text,
                        author_id=None, author_name=None, cards=None, context=None,
                        card_ids=None, frankl_mode=None, hours=None):
        """comment_type: 'gratitude' | 'user' (acknowledgements are their own
        table: app/models/acknowledgement.py). `context` (the Time/Effort/Care/...
        note) is only stored on a gratitude receipt."""
        try:
            rows = list(cls.objects(
                user_id=UUID(str(initiator_user_id)),
                exchange_id=UUID(str(exchange_id))
            ).defer(_NO_BLOB))
            if not rows:
                return False
            now = datetime.utcnow()
            row = rows[0]
            cards_json = json.dumps(cards) if cards else None
            if comment_type == 'gratitude':
                row.update(
                    gratitude_comment=text,
                    gratitude_comment_id=uuid.uuid4(),
                    gratitude_comment_timestamp=now,
                    gratitude_comment_cards=cards_json,
                    gratitude_comment_context=(context or None),
                    gratitude_card_ids=[UUID(str(c)) for c in (card_ids or [])] or None,
                    gratitude_frankl_mode=(frankl_mode or None),
                    effort_hours=hours,
                )
            elif comment_type == 'user':
                row.update(
                    user_comment=text,
                    user_comment_id=uuid.uuid4(),
                    user_comment_timestamp=now,
                    user_comment_cards=cards_json,
                )
            return True
        except Exception as e:
            print(f"Error adding comment: {e}")
            return False
