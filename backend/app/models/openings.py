# File: ./backend/app/models/openings.py
# Description: Openings service model — offers and requests in the gift economy.
# Class: Service — create() and get_all() backed by the logosphere.services table.

import uuid
import logging
import os
import base64
from app.utils.demo import is_agent
from datetime import datetime

from app.db import session as cassandra_session
from app.utils import ai_pictures, image_store, places


HELP, GIVE, LEND = 'help', 'give', 'lend'
KINDS = (HELP, GIVE, LEND)


def kind_fields(kind, time_commitment=None):
    """The stored columns for a kind: `borrow` follows it, so older apps and filters keep reading loans right."""
    return {'kind': kind, 'borrow': kind == LEND, 'time_commitment': time_commitment if kind == HELP else None}


def _feed(service_or_id):
    """Keep the openings list in step (app/utils/openings_feed.py). Never fails a write: start-up repairs."""
    try:
        from app.utils import openings_feed
        openings_feed.sync(service_or_id)
    except Exception as e:  # noqa: BLE001
        logging.error(f'Openings feed not kept for {getattr(service_or_id, "service_id", service_or_id)}: {e}')


class Service:
    def __init__(self, service_id, type, title, description, provider_id, provider_name,
                 sphere_id, sphere_name, status, values, likes=0, project_name=None, image_key=None,
                 cadence='single', accepted_by=None, accepted_by_name=None, created_at=None,
                 accepted_at=None, in_progress_at=None, completed_at=None, image=None,
                 acting_user_id=None, acting_user_name=None,
                 version=1, is_current=True, replaces_service_id=None,
                 image_ref_service_id=None, has_image=None, image_object=None, place=None,
                 borrow=None, shared_with=None, kind=None, time_commitment=None, requirements=None,
                 document_ids=None, checklist_id=None, event_id=None):
        # What it is about: time and help, a thing to give, a thing to lend. None: not said (older openings).
        self.kind = kind if kind in KINDS else (LEND if borrow else None)
        self.borrow = bool(borrow) or self.kind == LEND  # a loan: it comes back
        self.time_commitment = time_commitment if self.kind == HELP else None
        self.requirements = list(requirements or [])   # what whoever takes it up ticks (app/utils/requirements.py)
        self.document_ids = list(document_ids or [])   # its group's documents it attaches (app/utils/documents.py)
        self.checklist_id = checklist_id                # one of its group's checklists (app/utils/checklists.py)
        self.event_id = event_id if self.kind == HELP else None     # a Help opening may link an event
        self.shared_with = set(shared_with or ())       # spheres beside its own
        self.place = place          # JSON (app/utils/places.py); to_dict tells only its words
        self.service_id = service_id
        self.type = type
        self.title = title
        self.description = description
        self.provider_id = provider_id
        self.provider_name = provider_name
        self.sphere_id = sphere_id
        self.sphere_name = sphere_name
        self.status = status
        self.values = values
        self.likes = likes or 0
        self.project_name = project_name
        self.image_key = image_key
        self.cadence = cadence or 'single'
        self.accepted_by = accepted_by
        self.accepted_by_name = accepted_by_name
        self.created_at = created_at
        self.accepted_at = accepted_at
        self.in_progress_at = in_progress_at
        self.completed_at = completed_at
        self.image = image
        # When an entity (sphere/alliance/project) is the provider, these name
        # the human who actually posted it — "Joe on behalf of <Entity>".
        self.acting_user_id = acting_user_id
        self.acting_user_name = acting_user_name
        # Versioning (Phase 6): editing an opening that already has a related
        # exchange branches a new current version and freezes the old one, so
        # each exchange keeps linking to the exact version it was created from.
        self.version = version or 1
        self.is_current = True if is_current is None else bool(is_current)
        self.replaces_service_id = replaces_service_id
        # A branched version doesn't copy the (large) banner blob; it points at
        # the row that holds it. get_image() follows the reference.
        self.image_ref_service_id = image_ref_service_id
        self._has_image = has_image
        # The banner's key in the bucket (app/utils/image_store), when it is there.
        self.image_object = image_object

    def picture_key(self):
        """The bucket key of its banner; a version borrows the one it was branched from."""
        if self.image_object:
            return self.image_object
        ref = self.image_ref_service_id
        return type(self).image_object_of(ref) if ref else None

    def to_dict(self, include_image=True):
        # `include_image=False` (used by the openings LIST) omits the base64
        # blob — clients load it lazily from GET /api/openings/<id>/image
        # instead. Shipping every opening's banner inline made the list
        # response multi-megabyte and pressured the DB/app under load.
        def _iso(v):
            return v.isoformat() if v else None
        return {
            'service_id': str(self.service_id),
            'id': str(self.service_id),
            'type': self.type,
            'title': self.title,
            'description': self.description,
            'provider': self.provider_name,
            'provider_id': str(self.provider_id) if self.provider_id else None,
            'sphere_id': str(self.sphere_id) if self.sphere_id else None,
            'spheres': [self.sphere_name] if self.sphere_name else [],
            'status': self.status,
            'values': self.values or [],
            'likes': self.likes or 0,
            'project_name': self.project_name,
            'image_key': self.image_key,
            'cadence': self.cadence or 'single',
            'accepted_by': str(self.accepted_by) if self.accepted_by else None,
            'accepted_by_name': self.accepted_by_name,
            'created_at': _iso(self.created_at),
            'accepted_at': _iso(self.accepted_at),
            'in_progress_at': _iso(self.in_progress_at),
            'completed_at': _iso(self.completed_at),
            'location': places.label_of(self.place),
            'image_is_ai': ai_pictures.is_ai_key(self.picture_key()),
            'has_image': bool(self.image or self.image_ref_service_id) if self._has_image is None else bool(self._has_image or self.image_ref_service_id),
            'image': (base64.b64encode(self.image).decode('utf-8') if self.image else None) if include_image else None,
            'acting_user_id': str(self.acting_user_id) if self.acting_user_id else None,
            'acting_user': self.acting_user_name,
            'version': self.version,
            'is_current': self.is_current,
            'replaces_service_id': str(self.replaces_service_id) if self.replaces_service_id else None,
            'borrow': self.borrow,
            'kind': self.kind,
            'time_commitment': self.time_commitment,
            'requirements': self.requirements,
            'document_ids': [str(i) for i in self.document_ids],
            'checklist_id': str(self.checklist_id) if self.checklist_id else None,
            'event_id': str(self.event_id) if self.event_id else None,
        }

    @classmethod
    def create(cls, data, provider_id):
        service_id = uuid.uuid4()
        type_ = data.get('type', 'offer')
        title = data['title']
        description = data.get('description', '')
        provider_name = data.get('provider_name', '')
        sphere_id = data.get('sphere_id')
        if isinstance(sphere_id, str) and sphere_id:
            sphere_id = uuid.UUID(sphere_id)
        else:
            sphere_id = None
        sphere_name = data.get('sphere_name')
        status = data.get('status', 'Posted')
        values = data.get('values', [])
        project_name = data.get('project_name')
        image_key = data.get('image_key')
        cadence = data.get('cadence') if data.get('cadence') in ('single', 'perpetual') else 'single'
        acting_user_id = data.get('acting_user_id')
        if isinstance(acting_user_id, str) and acting_user_id:
            acting_user_id = uuid.UUID(acting_user_id)
        elif not isinstance(acting_user_id, uuid.UUID):
            acting_user_id = None
        acting_user_name = data.get('acting_user_name')
        kind = data.get('kind') if data.get('kind') in KINDS else (LEND if data.get('borrow') else None)
        stored = kind_fields(kind, data.get('time_commitment')) if kind else {
            'kind': None, 'borrow': False, 'time_commitment': None}
        borrow, shared_with = stored['borrow'], set(data.get('shared_with') or ())
        requirements = list(data.get('requirements') or [])
        document_ids = list(data.get('document_ids') or [])
        checklist_id = data.get('checklist_id')
        event_id = data.get('event_id') if stored['kind'] == HELP else None

        # Look up provider name from users table if not supplied by the client.
        if not provider_name:
            try:
                row = cassandra_session.execute(
                    "SELECT name, surname FROM users WHERE user_id = %s", [provider_id]
                ).one()
                if row:
                    provider_name = f"{row.name or ''} {row.surname or ''}".strip()
            except Exception as e:
                logging.warning(f'Could not look up provider name: {e}')

        created_at = datetime.utcnow()
        logging.info(f'Creating service with service_id: {service_id}')
        query = """
        INSERT INTO services (service_id, type, title, description, provider_id, provider_name,
                              sphere_id, sphere_name, status, created_at, values, likes, project_name,
                              image_key, cadence, acting_user_id, acting_user_name, borrow, shared_with,
                              kind, time_commitment, requirements, document_ids, checklist_id, event_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        cassandra_session.execute(query, (
            service_id, type_, title, description, provider_id, provider_name,
            sphere_id, sphere_name, status, created_at, values, 0, project_name, image_key, cadence,
            acting_user_id, acting_user_name, borrow, shared_with or None, stored['kind'], stored['time_commitment'],
            requirements or None, document_ids or None, checklist_id, event_id
        ))
        made = cls(service_id, type_, title, description, provider_id, provider_name,
                   sphere_id, sphere_name, status, values, 0, project_name, image_key, cadence,
                   created_at=created_at, acting_user_id=acting_user_id, acting_user_name=acting_user_name,
                   borrow=borrow, shared_with=shared_with, is_current=True, kind=stored['kind'],
                   time_commitment=stored['time_commitment'], requirements=requirements,
                   document_ids=document_ids, checklist_id=checklist_id, event_id=event_id)
        _feed(made)
        return made

    @classmethod
    def _from_row(cls, r):
        return cls(
            r.service_id, r.type, r.title, r.description, r.provider_id,
            r.provider_name, r.sphere_id, getattr(r, 'sphere_name', None),
            r.status, r.values, getattr(r, 'likes', 0),
            getattr(r, 'project_name', None), getattr(r, 'image_key', None),
            getattr(r, 'cadence', None), getattr(r, 'accepted_by', None),
            getattr(r, 'accepted_by_name', None), getattr(r, 'created_at', None),
            getattr(r, 'accepted_at', None), getattr(r, 'in_progress_at', None),
            getattr(r, 'completed_at', None), getattr(r, 'image', None),
            getattr(r, 'acting_user_id', None), getattr(r, 'acting_user_name', None),
            version=getattr(r, 'version', None) or 1,
            is_current=getattr(r, 'is_current', None),
            replaces_service_id=getattr(r, 'replaces_service_id', None),
            image_ref_service_id=getattr(r, 'image_ref_service_id', None),
            has_image=getattr(r, 'has_image', None),
            image_object=getattr(r, 'image_object', None),
            place=getattr(r, 'place', None),
            borrow=getattr(r, 'borrow', None),
            shared_with=getattr(r, 'shared_with', None),
            kind=getattr(r, 'kind', None),
            time_commitment=getattr(r, 'time_commitment', None),
            requirements=getattr(r, 'requirements', None),
            document_ids=getattr(r, 'document_ids', None),
            checklist_id=getattr(r, 'checklist_id', None),
            event_id=getattr(r, 'event_id', None),
        )

    # Every column except the banner blob - the marketplace list never needs it.
    _LIST_COLS = ("service_id, type, title, description, provider_id, provider_name, sphere_id, "
                  "sphere_name, status, values, likes, project_name, image_key, cadence, accepted_by, "
                  "accepted_by_name, created_at, accepted_at, in_progress_at, completed_at, "
                  "acting_user_id, acting_user_name, version, is_current, replaces_service_id, "
                  "image_ref_service_id, has_image, image_object, place, borrow, shared_with, kind, time_commitment, "
                  "requirements, document_ids, checklist_id, event_id")

    DDL = ('ALTER TABLE services ADD IF NOT EXISTS borrow boolean',
           'ALTER TABLE services ADD IF NOT EXISTS shared_with set<uuid>',
           'ALTER TABLE services ADD IF NOT EXISTS kind text',
           'ALTER TABLE services ADD IF NOT EXISTS time_commitment text',
           'ALTER TABLE services ADD IF NOT EXISTS requirements list<text>',
           'ALTER TABLE services ADD IF NOT EXISTS document_ids list<uuid>',
           'ALTER TABLE services ADD IF NOT EXISTS checklist_id uuid',
           'ALTER TABLE services ADD IF NOT EXISTS event_id uuid',
           'ALTER TABLE opening_acceptances ADD IF NOT EXISTS take_part_id uuid')

    @classmethod
    def ensure_columns(cls):
        for statement in cls.DDL:
            cassandra_session.execute(statement)

    @classmethod
    def share(cls, service_id, sphere_ids):
        cassandra_session.execute('UPDATE services SET shared_with = %s WHERE service_id = %s',
                                  [set(sphere_ids) or None, service_id])
        _feed(service_id)

    @classmethod
    def unshare(cls, sphere_id, person=None):
        """Out of that sphere: all that was shared into it, or what that person posted."""
        changed = False
        for s in cls.get_all():
            if sphere_id in s.shared_with and (person is None or person in (s.provider_id, s.acting_user_id)):
                cls.share(s.service_id, s.shared_with - {sphere_id})
                changed = True
        return changed

    @classmethod
    def is_loan(cls, service_id):
        row = cassandra_session.execute('SELECT borrow FROM services WHERE service_id = %s', [service_id]).one()
        return bool(row and row.borrow)

    @classmethod
    def get_all(cls):
        """All openings without their banner blobs (has_image is a stored flag)."""
        rows = cassandra_session.execute(f"SELECT {cls._LIST_COLS} FROM services")
        return [cls._from_row(r) for r in rows]

    @classmethod
    def get_by_id(cls, service_id):
        # Not SELECT *: that also pulled the banner blob through the driver on
        # every opening view (megabytes, enough to stall the connection) only
        # for _from_row to ignore it. get_image serves the image itself.
        row = cassandra_session.execute(
            f"SELECT {cls._LIST_COLS} FROM services WHERE service_id = %s", [service_id]
        ).one()
        return cls._from_row(row) if row else None

    @classmethod
    def set_image(cls, service_id, image_bytes):
        obj, blob = image_store.store(image_bytes, 'banner')
        ai_pictures.note_upload(image_bytes, obj)
        cassandra_session.execute(
            "UPDATE services SET image = %s, image_object = %s, has_image = true WHERE service_id = %s",
            [blob, obj, service_id]
        )

    @classmethod
    def image_object_of(cls, service_id):
        # The bucket key of the opening's banner, following a version's
        # reference to the row that holds it; None when it has none there.
        row = cassandra_session.execute(
            "SELECT image_object, image_ref_service_id FROM services WHERE service_id = %s", [service_id]
        ).one()
        if not row:
            return None
        if getattr(row, 'image_object', None):
            return row.image_object
        ref = getattr(row, 'image_ref_service_id', None)
        return cls.image_object_of(ref) if ref and ref != service_id else None

    @classmethod
    def get_image(cls, service_id):
        """Just the image bytes for one opening — a single-partition read that
        keeps the (potentially large) blob out of the openings list payload."""
        row = cassandra_session.execute(
            "SELECT image, image_object, image_ref_service_id FROM services WHERE service_id = %s", [service_id]
        ).one()
        if not row:
            return None
        data = image_store.fetch(getattr(row, 'image_object', None), row.image)
        if data:
            return data
        ref = getattr(row, 'image_ref_service_id', None)
        if ref and ref != service_id:
            return cls.get_image(ref)
        return None

    @classmethod
    def mark_accepted(cls, service_id, accepter_id, accepter_name):
        """Lock a 'single' cadence opening to the accepter (display + prevents
        other accepts). No-op for 'perpetual'. Records when the Accepted phase
        of the progress bar was reached."""
        cassandra_session.execute(
            "UPDATE services SET status = %s, accepted_by = %s, accepted_by_name = %s, "
            "accepted_at = %s WHERE service_id = %s",
            ['Accepted', accepter_id, accepter_name, datetime.utcnow(), service_id]
        )
        _feed(service_id)

    @classmethod
    def set_status(cls, service_id, status):
        """Set status and, for the phases the progress bar tracks a date for,
        stamp when that phase was reached."""
        phase_column = {'In Progress': 'in_progress_at', 'Completed': 'completed_at'}.get(status)
        if phase_column:
            cassandra_session.execute(
                f"UPDATE services SET status = %s, {phase_column} = %s WHERE service_id = %s",
                [status, datetime.utcnow(), service_id]
            )
        else:
            cassandra_session.execute(
                "UPDATE services SET status = %s WHERE service_id = %s", [status, service_id]
            )
        _feed(service_id)

    # ── Versioning (edit history for openings tied to an exchange) ─────────────
    _EDITABLE = ('title', 'description', 'values', 'borrow', 'kind', 'time_commitment', 'requirements',
                 'document_ids', 'checklist_id', 'event_id')

    @classmethod
    def has_related_exchange(cls, service_id):
        """True once at least one acceptance of this opening has been confirmed —
        i.e. an exchange has started from it. Such a version must be frozen."""
        return any(a['status'] == 'confirmed' for a in cls.acceptances(service_id))

    @classmethod
    def update_in_place(cls, service_id, edits):
        """Overwrite the given editable fields on an opening — used only while it
        has no related exchange, so no history need be preserved."""
        sets, params = [], []
        for k in cls._EDITABLE:
            if k in edits:
                sets.append(f"{k} = %s")
                params.append(edits[k])
        if not sets:
            return
        params.append(service_id)
        cassandra_session.execute(
            f"UPDATE services SET {', '.join(sets)} WHERE service_id = %s", params)

    @classmethod
    def create_version(cls, old, edits):
        """Branch a new current version from `old` (a Service), applying `edits`.
        The old row is frozen (is_current=False) and keeps the content the
        existing exchange was created from; the returned new row becomes the
        live opening in the marketplace."""
        new_id = uuid.uuid4()
        title = edits.get('title', old.title)
        description = edits.get('description', old.description)
        values = edits.get('values', old.values)
        created_at = datetime.utcnow()
        # Point at whichever row actually holds the banner bytes (the root of
        # the chain) instead of duplicating the blob per version.
        image_ref = old.image_ref_service_id if old.image_ref_service_id else (
            old.service_id if (old.image or old.image_object or old._has_image) else None)
        cassandra_session.execute(
            """INSERT INTO services (service_id, type, title, description, provider_id,
               provider_name, sphere_id, sphere_name, status, created_at, values, likes,
               project_name, image_key, cadence, acting_user_id, acting_user_name,
               version, is_current, replaces_service_id, image_ref_service_id, place, borrow, shared_with,
               kind, time_commitment, requirements, document_ids, checklist_id, event_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [new_id, old.type, title, description, old.provider_id, old.provider_name,
             old.sphere_id, old.sphere_name, 'Posted', created_at, values or [], 0,
             old.project_name, old.image_key, old.cadence, old.acting_user_id,
             old.acting_user_name, (old.version or 1) + 1, True, old.service_id, image_ref, old.place,
             edits.get('borrow', old.borrow), old.shared_with or None,
             edits.get('kind', old.kind), edits.get('time_commitment', old.time_commitment),
             edits.get('requirements', old.requirements) or None,
             edits.get('document_ids', old.document_ids) or None,
             edits.get('checklist_id', old.checklist_id),
             edits.get('event_id', old.event_id)])
        # Freeze the previous version so it no longer appears as the live opening.
        cassandra_session.execute(
            "UPDATE services SET is_current = false WHERE service_id = %s", [old.service_id])
        # Pending (unconfirmed) acceptances belong to the live opening: carry
        # them forward so the provider can still confirm them on the new version.
        for a in cls.acceptances(old.service_id, status='pending'):
            cassandra_session.execute(
                "INSERT INTO opening_acceptances (service_id, accepter_id, accepter_name, status, "
                "created_at, acting_user_id, acting_user_name, take_part_id) VALUES (%s,%s,%s,'pending',%s,%s,%s,%s)",
                [new_id, uuid.UUID(a['accepter_id']), a['accepter_name'], a['created_at'],
                 uuid.UUID(a['acting_user_id']) if a.get('acting_user_id') else None,
                 a.get('acting_user_name'), uuid.UUID(a['take_part_id']) if a.get('take_part_id') else None])
            cassandra_session.execute(
                "DELETE FROM opening_acceptances WHERE service_id = %s AND accepter_id = %s",
                [old.service_id, uuid.UUID(a['accepter_id'])])
        _feed(old.service_id)
        made = cls.get_by_id(new_id)
        _feed(made)
        return made

    @classmethod
    def get_history(cls, service_id):
        """Ordered list (newest→oldest) of the *previous* versions of an opening,
        walking the replaces_service_id chain backward from the current one.
        Every version in the chain is a frozen one that a version-branching edit
        created, so each relates to an exchange by construction."""
        history = []
        cur = cls.get_by_id(service_id)
        seen = set()
        while cur and cur.replaces_service_id and cur.replaces_service_id not in seen:
            seen.add(cur.replaces_service_id)
            prev = cls.get_by_id(cur.replaces_service_id)
            if not prev:
                break
            history.append(prev)
            cur = prev
        return history

    # ── Acceptances (two-step: accept → provider confirms → exchange) ──────────
    @staticmethod
    def _acceptance_dict(r):
        return {
            'accepter_id': str(r.accepter_id),
            'accepter_name': r.accepter_name,
            'status': r.status,
            'exchange_id': str(r.exchange_id) if r.exchange_id else None,
            'created_at': r.created_at,
            # Set when the accepter is an entity (alliance/project) and a human
            # accepted on its behalf — "Joe on behalf of <Entity>".
            'acting_user_id': str(r.acting_user_id) if getattr(r, 'acting_user_id', None) else None,
            'acting_user_name': getattr(r, 'acting_user_name', None),
            # The human behind the acceptance is an AI persona.
            'is_agent': is_agent(getattr(r, 'acting_user_id', None) or r.accepter_id),
            # Its ticks, and the exchange's once confirmed (app/utils/requirements.py).
            'take_part_id': str(r.take_part_id) if getattr(r, 'take_part_id', None) else None,
        }

    @classmethod
    def record_acceptance(cls, service_id, accepter_id, accepter_name,
                          acting_user_id=None, acting_user_name=None, take_part_id=None):
        """Register a pending acceptance. Idempotent per (service, accepter).
        When accepting on behalf of an entity, `accepter_id` is the entity and
        `acting_user_*` name the human who acted."""
        cassandra_session.execute(
            "INSERT INTO opening_acceptances "
            "(service_id, accepter_id, accepter_name, status, created_at, "
            "acting_user_id, acting_user_name, take_part_id) "
            "VALUES (%s, %s, %s, 'pending', %s, %s, %s, %s)",
            [service_id, accepter_id, accepter_name, datetime.utcnow(),
             acting_user_id, acting_user_name, take_part_id]
        )

    @classmethod
    def set_take_part(cls, service_id, accepter_id, take_part_id):
        """An acceptance made before its opening asked for ticks gets somewhere to keep them."""
        cassandra_session.execute(
            "UPDATE opening_acceptances SET take_part_id = %s WHERE service_id = %s AND accepter_id = %s",
            [take_part_id, service_id, accepter_id])

    _ACC_COLS = ("accepter_id, accepter_name, status, exchange_id, created_at, "
                 "acting_user_id, acting_user_name, take_part_id")

    @classmethod
    def get_acceptance(cls, service_id, accepter_id):
        row = cassandra_session.execute(
            f"SELECT {cls._ACC_COLS} FROM opening_acceptances "
            "WHERE service_id = %s AND accepter_id = %s",
            [service_id, accepter_id]
        ).one()
        return cls._acceptance_dict(row) if row else None

    @classmethod
    def acceptance_for_actor(cls, service_id, user_id):
        """The acceptance a human is party to on this opening — either accepted
        personally (accepter_id == user) or on an entity's behalf
        (acting_user_id == user). Used for the accepter's own 'my acceptance'
        view, which must resolve even when the entity, not the human, is the
        row's accepter."""
        direct = cls.get_acceptance(service_id, user_id)
        if direct:
            return direct
        for a in cls.acceptances(service_id):
            if a.get('acting_user_id') and str(a['acting_user_id']) == str(user_id):
                return a
        return None

    @classmethod
    def acceptances(cls, service_id, status=None):
        rows = cassandra_session.execute(
            f"SELECT {cls._ACC_COLS} FROM opening_acceptances WHERE service_id = %s",
            [service_id]
        )
        out = []
        for r in rows:
            if status and r.status != status:
                continue
            out.append(cls._acceptance_dict(r))
        return out

    @classmethod
    def all_acceptances(cls):
        """{service_id: [acceptance dict, ...]} for every opening in one read -
        the marketplace list used to query each opening separately."""
        out = {}
        for r in cassandra_session.execute(f"SELECT service_id, {cls._ACC_COLS} FROM opening_acceptances"):
            out.setdefault(r.service_id, []).append(cls._acceptance_dict(r))
        return out

    @classmethod
    def activity_summary(cls, service_id, provider_id, accs=None):
        """For a 'perpetual' opening, aggregate the many acceptances it has
        gathered into one activation date per progress-bar phase:
        - accepted:    latest acceptance of any status (someone said yes)
        - in_progress: latest CONFIRMED acceptance (an exchange is underway)
        - completed:   latest confirmed acceptance whose spawned exchange has
                       reached a finished/receipted state (approximated by that
                       exchange's own timestamps, since meaning_trail doesn't
                       track a dedicated "became Finished" moment)
        `provider_id` is the opening's provider = the initiator of every exchange
        it spawned, letting the completion lookup be a full-PK point read.
        Returns None fields where that phase has never been reached.
        `accs` may pass this opening's acceptances when already loaded."""
        if accs is None:
            accs = cls.acceptances(service_id)
        confirmed = [a for a in accs if a['status'] == 'confirmed' and a['exchange_id']]

        accepted_last = max((a['created_at'] for a in accs if a['created_at']), default=None)
        in_progress_last = max((a['created_at'] for a in confirmed if a['created_at']), default=None)

        completed_last = None
        if confirmed:
            from app.models.meaning_trail import MeaningTrail
            for a in confirmed:
                info = MeaningTrail.get_completion_signal(a['exchange_id'], provider_id)
                if info and (completed_last is None or info > completed_last):
                    completed_last = info

        return {
            'accepted_count': len(accs),
            'accepted_last_at': accepted_last.isoformat() if accepted_last else None,
            'in_progress_count': len(confirmed),
            'in_progress_last_at': in_progress_last.isoformat() if in_progress_last else None,
            'completed_last_at': completed_last.isoformat() if completed_last else None,
        }

    @classmethod
    def claim_confirmation(cls, service_id, accepter_id):
        """Atomically move a pending acceptance to 'confirmed' (lightweight
        transaction). Returns True if this call won the claim, False if it was
        already confirmed/removed by a concurrent request."""
        row = cassandra_session.execute(
            "UPDATE opening_acceptances SET status = 'confirmed' "
            "WHERE service_id = %s AND accepter_id = %s IF status = 'pending'",
            [service_id, accepter_id]
        ).one()
        return bool(row and row.applied)

    @classmethod
    def release_confirmation(cls, service_id, accepter_id):
        """Undo claim_confirmation when the exchange couldn't be created."""
        cassandra_session.execute(
            "UPDATE opening_acceptances SET status = 'pending' "
            "WHERE service_id = %s AND accepter_id = %s IF status = 'confirmed'",
            [service_id, accepter_id]
        )

    @classmethod
    def mark_confirmed(cls, service_id, accepter_id, exchange_id):
        cassandra_session.execute(
            "UPDATE opening_acceptances SET status = 'confirmed', exchange_id = %s "
            "WHERE service_id = %s AND accepter_id = %s",
            [exchange_id, service_id, accepter_id]
        )

    @classmethod
    def claim_single(cls, service_id):
        """For a single-cadence opening: atomically move it to 'In Progress'
        (taking it off the marketplace). Returns False if another confirm got
        there first, or it was already completed/cancelled."""
        row = cassandra_session.execute(
            "UPDATE services SET status = 'In Progress', in_progress_at = %s "
            "WHERE service_id = %s IF status IN ('Posted', 'Open', 'Accepted')",
            [datetime.utcnow(), service_id]
        ).one()
        _feed(service_id)
        return bool(row and row.applied)

    @classmethod
    def cancel(cls, service_id):
        """Withdraw an opening (LWT so it can't race a concurrent confirm that
        is moving a single opening into an exchange). Returns False if the
        opening was no longer in a cancellable state."""
        row = cassandra_session.execute(
            "UPDATE services SET status = 'Cancelled', accepted_by = null, accepted_by_name = null "
            "WHERE service_id = %s IF status IN ('Posted', 'Open', 'Accepted', 'In Progress')",
            [service_id]
        ).one()
        _feed(service_id)
        return bool(row and row.applied)

    @classmethod
    def remove_acceptance(cls, service_id, accepter_id):
        cassandra_session.execute(
            "DELETE FROM opening_acceptances WHERE service_id = %s AND accepter_id = %s",
            [service_id, accepter_id]
        )

    @classmethod
    def reopen(cls, service_id):
        """Clear the single-opening lock so others may accept it again."""
        cassandra_session.execute(
            "UPDATE services SET status = 'Posted', accepted_by = null, accepted_by_name = null "
            "WHERE service_id = %s", [service_id]
        )
        _feed(service_id)

    # ── Likes ────────────────────────────────────────────────────────────────
    # Per-user rows in opening_likes; count = COUNT(*) per service_id partition.
    @classmethod
    def like_count(cls, service_id):
        row = cassandra_session.execute(
            "SELECT COUNT(*) AS n FROM opening_likes WHERE service_id = %s", [service_id]
        ).one()
        return int(row.n) if row else 0

    @classmethod
    def all_likes(cls):
        """{service_id: [user_id, ...]} for every opening in one read."""
        out = {}
        for r in cassandra_session.execute("SELECT service_id, user_id FROM opening_likes"):
            out.setdefault(r.service_id, []).append(r.user_id)
        return out

    @classmethod
    def liker_ids(cls, service_id, limit=50):
        rows = cassandra_session.execute(
            f"SELECT user_id FROM opening_likes WHERE service_id = %s LIMIT {int(limit)}", [service_id])
        return [r.user_id for r in rows]

    @classmethod
    def likers(cls, service_id, limit=50):
        """Who appreciated this opening - [{id, name}], not just a number."""
        rows = cassandra_session.execute(
            f"SELECT user_id FROM opening_likes WHERE service_id = %s LIMIT {int(limit)}", [service_id])
        ids = [r.user_id for r in rows]
        from app.utils.names import resolve_user_names
        names = resolve_user_names(ids)
        return [{'id': str(i), 'name': names.get(i, 'Member')} for i in ids]

    @classmethod
    def is_liked_by(cls, service_id, user_id):
        row = cassandra_session.execute(
            "SELECT user_id FROM opening_likes WHERE service_id = %s AND user_id = %s",
            [service_id, user_id]
        ).one()
        return row is not None

    @classmethod
    def set_like(cls, service_id, user_id, liked):
        """Idempotently set the like to the requested state (a repeated request
        is a no-op rather than a flip). Returns (liked, count)."""
        if liked:
            cassandra_session.execute(
                "INSERT INTO opening_likes (service_id, user_id) VALUES (%s, %s)",
                [service_id, user_id])
        else:
            cassandra_session.execute(
                "DELETE FROM opening_likes WHERE service_id = %s AND user_id = %s",
                [service_id, user_id])
        return bool(liked), cls.like_count(service_id)

    @classmethod
    def toggle_like(cls, service_id, user_id):
        """Add the like if absent, remove it if present. Returns (liked, count)."""
        if cls.is_liked_by(service_id, user_id):
            cassandra_session.execute(
                "DELETE FROM opening_likes WHERE service_id = %s AND user_id = %s",
                [service_id, user_id]
            )
            liked = False
        else:
            cassandra_session.execute(
                "INSERT INTO opening_likes (service_id, user_id) VALUES (%s, %s)",
                [service_id, user_id]
            )
            liked = True
        return liked, cls.like_count(service_id)
