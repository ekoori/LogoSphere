import logging
import uuid
from datetime import datetime
from flask import request, jsonify, current_app as app
from app.db import session
from app.models.openings import GIVE, HELP, KINDS, LEND, Service, kind_fields
from app.models.user import User
from app.models.meaning_trail import MeaningTrail
from app.models.spheres import Sphere
from app.utils.permissions import can_manage_entity, get_entity_info, entity_sphere_ids, is_platform_admin
from app.utils.validation import is_supported_image, entity_image_response
from app.middleware.session_middleware import optional_session, validate_session
from app.models.notification import Notification
from app.utils.demo import is_agent, is_demo_sphere
from app.utils.access import Sight, as_uuid
from app.utils import checklists, documents, events, evidence, groups, links, messaging, openings_feed, places, requirements, safety
from app.utils.search_vectors import invalidate_index

logger = logging.getLogger(__name__)


def _is_party(service, user_id):
    """True if `user_id` is on the providing side of the opening: the provider
    themself, the human who posted it on an entity's behalf, or — when the
    provider is a sphere/alliance/project — a human who manages that entity.
    For an alliance, its confirm_policy widens or narrows who may act: 'lead'
    (Lead only), 'board' (Lead + Board, the default), 'any-member'.

    Deliberately NOT true for platform admins as such: an admin may manage any
    opening (see _can_manage) but is not a party to it, so they can still
    accept other people's openings and don't see every opening as their own."""
    if not user_id:
        return False
    if str(service.provider_id) == str(user_id):
        return True
    if getattr(service, 'acting_user_id', None) and str(service.acting_user_id) == str(user_id):
        return True
    from app.models.alliance import Alliance
    alliance = Alliance.get_by_id(service.provider_id)
    if alliance:
        uid = uuid.UUID(str(user_id))
        policy = getattr(alliance, 'confirm_policy', None) or 'board'
        if alliance.admin1 == uid:
            return True
        role = (alliance.member_roles or {}).get(uid)
        if policy == 'lead':
            return False
        if policy == 'any-member':
            return uid in (alliance.members or [])
        return role in ('admin', 'steward')
    return can_manage_entity(service.provider_id, user_id, include_platform_admin=False)


def _can_manage(service, user_id):
    """Who may edit / confirm / decline / cancel an opening: its party, or a
    platform administrator."""
    return _is_party(service, user_id) or is_platform_admin(user_id)


# Kept for callers outside this module (older name).
_is_provider_or_manager = _can_manage


def _project_is_closed(name=None, project_id=None):
    """A closed (archived) project takes no new openings."""
    from app.models.project import Project
    if project_id:
        p = Project.get_by_id(project_id)
        return bool(p and getattr(p, 'phase', 'ongoing') == 'closed')
    if name:
        for p in Project.get_all():
            if p.name == name:
                return getattr(p, 'phase', 'ongoing') == 'closed'
    return False


OPENING_TYPES = ('offer', 'need')
# Said by the server, never taken from the request.
SERVER_SET = ('status', 'provider_name', 'acting_user_id', 'acting_user_name', 'sphere_name', 'shared_with',
              'also_sphere_ids')
SHARES_MOST = 10


def _shared_spheres(sight, home, wanted, already=frozenset()):
    """(the spheres to share it with, None), or (None, (message, status))."""
    if not isinstance(wanted, list):
        return None, ('Say which spheres.', 400)
    ids = {as_uuid(raw) for raw in wanted}
    if None in ids:
        return None, ("That isn't a sphere.", 400)
    ids.discard(home)
    if not ids:
        return ids, None
    if not home:
        return None, ("It's for everyone already.", 400)
    if len(ids) > SHARES_MOST:
        return None, (f'An opening can be shared with up to {SHARES_MOST} more spheres.', 400)
    for key in ids - already:
        if not sight.member_of(key):        # the admin override doesn't post for others
            return None, ('You can share it only into spheres you are in.', 403)
        # A demo sphere's personas act on what's there, and evidence goes by the opening's own sphere.
        if is_demo_sphere(key) != is_demo_sphere(home):
            return None, ("Demo spheres and real ones don't mix: share it within one or the other.", 400)
    return ids, None


TIME_COMMITMENT_MAX = 60


def _kind_and_time(data, was=None):
    """({kind, borrow, time_commitment} as given, None), or (None, message). `was`: the opening being edited.
    `kind` wins; an app that only knows `borrow` still says a loan (True) or not a loan (False)."""
    kind = data['kind'] if 'kind' in data else (was.kind if was else None)
    if 'kind' in data and kind is not None and kind not in KINDS:
        return None, 'An opening is about help, a thing to give or a thing to lend.'
    if 'kind' not in data and 'borrow' in data:
        if not isinstance(data['borrow'], bool):
            return None, 'Is it a loan or not?'
        if data['borrow']:
            kind = LEND
        elif kind == LEND or (was and was.borrow):
            kind = GIVE
    said = data['time_commitment'] if 'time_commitment' in data else (was.time_commitment if was else None)
    if said is not None and not isinstance(said, str):
        return None, 'Say the time it takes in words, like "about 2 h a week".'
    said = ' '.join((said or '').split()) or None
    if said and len(said) > TIME_COMMITMENT_MAX:
        return None, f'Say the time it takes in {TIME_COMMITMENT_MAX} characters or fewer.'
    if not kind:
        return {'kind': None, 'borrow': False, 'time_commitment': None}, None
    return kind_fields(kind, said), None


def _clean_new_opening(data, user_id):
    """(data ready to store, None), or (None, (message, status))."""
    out = {k: v for k, v in data.items() if k not in SERVER_SET}
    out['type'] = data.get('type') or 'offer'
    if out['type'] not in OPENING_TYPES:
        return None, ('An opening is an offer or a need', 400)
    kind, wrong = _kind_and_time(data)
    if wrong:
        return None, (wrong, 400)
    out.update(kind)
    asks, wrong = requirements.clean(data.get('requirements'))
    if wrong:
        return None, (wrong, 400)
    out['requirements'] = asks
    sight = Sight(user_id)
    if data.get('sphere_id'):
        sphere = Sphere.get_by_id(data['sphere_id'])
        if not sphere:
            return None, ('Sphere not found', 404)
        if not sight.sphere(sphere.sphere_id):
            return None, ('Join the sphere first', 403)
        out['sphere_id'], out['sphere_name'] = str(sphere.sphere_id), sphere.name
    if data.get('also_sphere_ids'):
        shared, refused = _shared_spheres(sight, as_uuid(out.get('sphere_id')), data['also_sphere_ids'])
        if refused:
            return None, refused
        out['shared_with'] = shared
    name = data.get('project_name')
    if name:
        # A project shows openings that carry its name: only those who can see it add to it.
        from app.models.project import Project
        named = [p for p in Project.get_all() if p.name == name]
        if named and not any(sight.sphere(p.sphere_id) or sight.id in (p.participants or []) for p in named):
            return None, ("You can't post for that project", 403)
    return out, None


ATTACHED_MOST = 10


def _its_groups(provider_id, project_name, sphere_id):
    """The alliances and projects an opening belongs to: the one it is posted as, and the project it names."""
    found = set()
    poster = groups.find(provider_id) if provider_id else None
    if poster and poster.kind in documents.KINDS:
        found.add(poster.id)
    if project_name:
        from app.models.project import Project
        found |= {p.project_id for p in Project.get_all()
                  if p.name == project_name and (not sphere_id or str(p.sphere_id) == str(sphere_id))}
    return found


def _attachable(ids, provider_id, project_name, sphere_id):
    """(document ids to store, None) or (None, why not): documents of a group the opening belongs to."""
    if ids is None:
        return [], None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return None, 'Documents are a list of ids.'
    wanted = list(dict.fromkeys(as_uuid(i) for i in ids))
    if None in wanted:
        return None, 'Documents are a list of ids.'
    if len(wanted) > ATTACHED_MOST:
        return None, f'At most {ATTACHED_MOST} documents.'
    mine = _its_groups(provider_id, project_name, sphere_id)
    for doc_id in wanted:
        doc = documents.get(doc_id)
        if not doc or doc['removed'] or as_uuid(doc['group_id']) not in mine:
            return None, 'Attach documents of the group it is posted as, or of its project.'
    return wanted, None


def _carried_checklist(checklist_id, provider_id, project_name, sphere_id):
    """(checklist uuid or None, None) or (None, why not): one checklist of a group the opening belongs to."""
    if checklist_id is None:
        return None, None
    found = checklists.get(checklist_id) if isinstance(checklist_id, str) else None
    mine = _its_groups(provider_id, project_name, sphere_id)
    if not found or found['removed'] or as_uuid(found['group_id']) not in mine:
        return None, 'Use a checklist of the group it is posted as, or of its project.'
    return uuid.UUID(found['id']), None


def _linked_event(event_id, kind, user_id):
    """(event uuid or None, None) or (None, why not): a Help opening links one event its poster may manage."""
    if event_id is None:
        return None, None
    if kind != HELP:
        return None, 'Only an opening about time and help links an event.'
    event = events.get(event_id) if isinstance(event_id, str) else None
    if not event or not event.visible(Sight(user_id)) or event.cancelled_at:
        return None, 'That event is not there, or was cancelled.'
    if not event.managed(user_id):
        return None, 'Link an event you organise.'
    return event.event_id, None


def _event_brief(event_id, viewer):
    """What an opening shows of the event it links: its next date and spots left, for who may see it."""
    event = events.get(event_id) if event_id else None
    if not event or not event.visible(Sight(viewer)):
        return None
    upcoming = event.upcoming(datetime.utcnow())
    nxt = None
    if upcoming:
        going = sum(a == events.GOING for _, a, _ in events.answers_on(event.event_id, upcoming.day))
        nxt = {'day': upcoming.day, 'starts_at': upcoming.starts.isoformat(), 'ends_at': upcoming.ends.isoformat(),
               'going': going, 'spots_left': max(event.spots - going, 0) if event.spots else None}
    return {'id': str(event.event_id), 'title': event.title, 'cancelled': bool(event.cancelled_at),
            'spots': event.spots, 'next': nxt}


class _ListContext:
    """What the marketplace list needs, read once per request. Built opening
    by opening it took ~5 queries each - over a second for the demo's ~130."""

    def __init__(self, viewer, ids=None, sight=None):
        """`ids`: only these openings (a page), read one partition each instead of whole tables."""
        from app.utils.names import resolve_user_names
        self.viewer = viewer
        self.sight = sight or Sight(viewer)
        self.admin = self.sight.admin
        self._sphere_names = None
        if ids is None:
            self.likes = Service.all_likes()
            self.acceptances = Service.all_acceptances()
        else:
            self.likes = {sid: Service.liker_ids(sid) for sid in ids}
            self.acceptances = {sid: Service.acceptances(sid) for sid in ids}
        self.names = resolve_user_names({u for ids in self.likes.values() for u in ids})
        self.origin = places.of_person(viewer)
        self.sphere_places = places.sphere_places() if self.origin else {}
        self._party = {}

    def is_party(self, s):
        # Depends only on who provides it (and who posted for them).
        key = (str(s.provider_id), str(getattr(s, 'acting_user_id', None)))
        if key not in self._party:
            self._party[key] = self.viewer is not None and _is_party(s, self.viewer)
        return self._party[key]

    def sphere_names(self):
        if self._sphere_names is None:
            self._sphere_names = _sphere_names()
        return self._sphere_names

    def likers(self, sid):
        return [{'id': str(u), 'name': self.names.get(u, 'Member')} for u in self.likes.get(sid, [])[:50]]


def _sphere_names():
    return {r.sphere_id: r.name for r in session.execute('SELECT sphere_id, name FROM spheres')}


def _is_outsider(s, sight, is_party):
    """Sees it because it was shared with them, or they took it up: not from inside its sphere."""
    return not is_party and not sight.sphere(s.sphere_id)


def _without_its_spheres_people(d, viewer):
    """An opening as an outsider sees it: its sphere's people stay its own."""
    me = str(viewer)
    own = lambda a: me in (a.get('accepter_id'), a.get('acting_user_id'))
    d['liked_by'] = [p for p in d['liked_by'] if p['id'] == me]
    d['project_name'] = None
    if d.get('accepted_by') != me:
        d['accepted_by'] = d['accepted_by_name'] = None
    if 'exchanges' in d:
        d['exchanges'] = [a for a in d['exchanges'] if own(a)]
        d['history'] = []
        d['replaces_service_id'] = None


def _is_person(user_id):
    from app.utils.names import resolve_user_names
    return bool(resolve_user_names([user_id]).get(as_uuid(user_id)))


def _enrich_service(s, viewer, include_exchanges=False, ctx=None):
    """Build the full dict for one service, including viewer-relative fields.
    Shared by the list and single-item endpoints. `include_exchanges` adds the
    confirmed exchanges spawned from this opening (single-opening page only —
    it's an extra per-opening query we don't want in the marketplace list).
    `ctx` (a _ListContext) supplies preloaded likes and acceptances."""
    sid = s.service_id
    if ctx is not None:
        is_party = ctx.is_party(s)
        can_manage = is_party or ctx.admin
    else:
        is_party = viewer is not None and _is_party(s, viewer)
        can_manage = is_party or (viewer is not None and is_platform_admin(viewer))
    accs = ctx.acceptances.get(sid, []) if ctx is not None else None
    # The banner image is served separately via GET /api/openings/<id>/image
    # (see has_image) so it never bloats the list/detail JSON.
    d = s.to_dict(include_image=False)
    # Viewer-relative: "this is (one of) mine" vs "I may manage it" (a platform
    # admin can manage anyone's opening without being a party to it).
    d['is_provider'] = is_party
    d['can_manage'] = can_manage
    d['is_demo'] = is_demo_sphere(s.sphere_id)
    d['provider_is_agent'] = is_agent(getattr(s, 'acting_user_id', None) or s.provider_id)
    # Who to write to about it, also in lists: the human who posted it (a group has no inbox).
    who = getattr(s, 'acting_user_id', None) or s.provider_id
    d['contact_id'] = str(who) if viewer and who and _is_person(who) else None
    d['liked_by'] = ctx.likers(sid) if ctx is not None else Service.likers(sid)
    d['likes'] = len(d['liked_by'])
    d['liked_by_current_user'] = any(l['id'] == str(viewer) for l in d['liked_by']) if viewer else False
    if not can_manage:
        pending = []
    elif accs is not None:
        pending = [a for a in accs if a['status'] == 'pending']
    else:
        pending = Service.acceptances(sid, status='pending')
    # Your own acceptance is never yours to confirm (a platform admin can
    # manage other people's openings and accept them too); it reaches you as
    # my_acceptance instead.
    d['pending_acceptances'] = [a for a in pending
                                if viewer is None or str(viewer) not in (a['accepter_id'], a.get('acting_user_id'))]
    # Resolve the viewer's own acceptance even when they accepted on behalf of
    # an entity (the row is keyed by the entity, not the human).
    if not viewer:
        d['my_acceptance'] = None
    elif accs is not None:
        mine = [a for a in accs if a['accepter_id'] == str(viewer)] or \
               [a for a in accs if a.get('acting_user_id') == str(viewer)]
        d['my_acceptance'] = mine[0] if mine else None
    else:
        d['my_acceptance'] = Service.acceptance_for_actor(sid, viewer)
    d['activity'] = Service.activity_summary(sid, s.provider_id, accs=accs) if s.cadence == 'perpetual' else None
    origin = ctx.origin if ctx is not None else places.of_person(viewer)
    if origin:
        spheres = ctx.sphere_places if ctx is not None else places.sphere_places()
        # An opening that doesn't say where is as near as its sphere.
        d['distance'] = places.how_far(origin, s.place, spheres.get(s.sphere_id))
    else:
        d['distance'] = None
    if include_exchanges:
        # Who confirms sees each acceptance's ticks; whoever accepted, what is still to tick. Beside the
        # acceptances, not in them, so the list and this read tell the same about those.
        asks = requirements.items_for(s)
        d['acceptance_ticks'] = {
            a['accepter_id']: {
                'ticks': requirements.shown(a.get('take_part_id')),
                'missing': requirements.missing(asks, a.get('take_part_id')) if a['status'] == 'pending' else [],
            }
            for a in d['pending_acceptances'] + ([d['my_acceptance']] if d['my_acceptance'] else [])}
        d['documents'] = documents.titles(s.document_ids)
        d['checklist'] = checklists.on_opening(s.checklist_id)
        d['event'] = _event_brief(s.event_id, viewer)
        if can_manage:      # what its edit form may attach: the documents and checklists of its group and project
            its = list(filter(None, map(groups.find, _its_groups(s.provider_id, s.project_name, s.sphere_id))))
            d['attachable_documents'] = [
                {**doc, 'group_id': str(g.id), 'group_name': g.name} for g in its for doc in documents.of_group(g.id)]
            d['attachable_checklists'] = [
                {'id': c['id'], 'title': c['title'], 'group_id': str(g.id), 'group_name': g.name}
                for g in its for c in checklists.of_group(g.id)]
        d['point'] = places.exact_spot(s.place)
        d['exchanges'] = Service.acceptances(sid, status='confirmed')
        # Previous versions of this opening (each frozen because it had a
        # related exchange), with the exchange(s) that linked to them.
        history = []
        for hv in Service.get_history(sid):
            hd = hv.to_dict(include_image=False)
            hd['exchanges'] = Service.acceptances(hv.service_id, status='confirmed')
            history.append(hd)
        d['history'] = history
    sight = ctx.sight if ctx is not None else Sight(viewer)
    if s.shared_with:
        names = ctx.sphere_names() if ctx is not None else _sphere_names()
        # Who runs it sees them all; others only their own, or they'd learn which spheres the poster is in.
        told = s.shared_with if can_manage else s.shared_with & sight.spheres
        d['shared_with'] = sorted(({'id': str(i), 'name': names[i]} for i in told if i in names),
                                  key=lambda x: (x['name'] or '').lower())
    else:
        d['shared_with'] = []
    if _is_outsider(s, sight, is_party):
        _without_its_spheres_people(d, viewer)
    return d


@validate_session
def create_service(user_id=None):
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        data = request.get_json() or {}
        if not data.get('title'):
            return jsonify({'message': 'Service title is required'}), 400
        data, refused = _clean_new_opening(data, user_id)
        if refused:
            return jsonify({'message': refused[0]}), refused[1]

        # An opening may be posted "as" a sphere/alliance/project instead of
        # the human posting it — the entity becomes the provider, so the
        # opening (and any exchange it spawns) lives under the entity's own
        # identity rather than the manager's personal profile.
        acting_as_id = data.get('acting_as_id')
        if data.get('project_name') and _project_is_closed(name=data.get('project_name')):
            return jsonify({'message': 'That project is closed and takes no new openings'}), 409
        if acting_as_id:
            if not can_manage_entity(acting_as_id, user_id):
                return jsonify({'message': 'Not authorized to post on behalf of this entity'}), 403
            info = get_entity_info(acting_as_id)
            if not info:
                return jsonify({'message': 'Unknown entity'}), 400
            if info['kind'] == 'project' and _project_is_closed(project_id=acting_as_id):
                return jsonify({'message': 'This project is closed and takes no new openings'}), 409
            provider_id = uuid.UUID(str(acting_as_id))
            # Record which human posted on the entity's behalf → "Joe on behalf
            # of <Entity>" — the entity is the provider, but the act is attributed.
            actor = User.get(str(user_id))
            actor_name = None
            if actor:
                actor_name = f"{actor.name or ''} {actor.surname or ''}".strip() or 'A member'
            data = {**data, 'provider_name': info['name'],
                    'acting_user_id': str(user_id), 'acting_user_name': actor_name}
        else:
            provider_id = uuid.UUID(str(user_id))
        attached, wrong = _attachable(data.get('document_ids'), provider_id, data.get('project_name'),
                                      data.get('sphere_id'))
        if wrong:
            return jsonify({'message': wrong}), 400
        carried, wrong = _carried_checklist(data.get('checklist_id'), provider_id, data.get('project_name'),
                                            data.get('sphere_id'))
        if wrong:
            return jsonify({'message': wrong}), 400
        linked, wrong = _linked_event(data.get('event_id'), data.get('kind'), user_id)
        if wrong:
            return jsonify({'message': wrong}), 400
        data = {**data, 'document_ids': attached, 'checklist_id': carried, 'event_id': linked}

        new_service = Service.create(data=data, provider_id=provider_id)
        if linked:
            events.link_opening(linked, new_service.service_id)
        logger.info(f"Created service {new_service.service_id}")
        return jsonify(new_service.to_dict()), 201
    except Exception as e:
        logger.error(f"Error in create_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def edit_opening(service_id, user_id=None):
    """Edit an opening's title/description/values.

    If the opening already has a related exchange, the current version is frozen
    and a new current version is branched (so the exchange keeps linking to the
    exact version it was created from). Otherwise the opening is edited in place.
    A frozen (historical) version can never be edited directly.
    """
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        if not _is_provider_or_manager(service, user_id):
            return jsonify({'message': 'Only the provider can edit this opening'}), 403
        if not service.is_current:
            return jsonify({'message': 'This is a past version and can no longer be edited'}), 409

        data = request.get_json(silent=True) or {}
        edits = {}
        if 'title' in data:
            title = (data.get('title') or '').strip()
            if not title:
                return jsonify({'message': 'Title cannot be empty'}), 400
            edits['title'] = title
        if 'description' in data:
            edits['description'] = data.get('description') or ''
        if 'values' in data and isinstance(data['values'], list):
            edits['values'] = data['values']
        # These may come unchanged with the rest of a form: only a change counts.
        said = {'kind', 'borrow', 'time_commitment', 'requirements', 'document_ids', 'checklist_id',
                'event_id'} & set(data)
        if said & {'kind', 'borrow', 'time_commitment'}:
            kind, wrong = _kind_and_time(data, was=service)
            if wrong:
                return jsonify({'message': wrong}), 400
            edits.update({k: v for k, v in kind.items()
                          if v != {'kind': service.kind, 'borrow': service.borrow,
                                   'time_commitment': service.time_commitment}[k]})
        if 'requirements' in said:
            asks, wrong = requirements.clean(data['requirements'])
            if wrong:
                return jsonify({'message': wrong}), 400
            if asks != service.requirements:
                edits['requirements'] = asks
        if 'document_ids' in said:
            attached, wrong = _attachable(data['document_ids'], service.provider_id, service.project_name,
                                          service.sphere_id)
            if wrong:
                return jsonify({'message': wrong}), 400
            if attached != service.document_ids:
                edits['document_ids'] = attached
        if 'checklist_id' in said:
            carried, wrong = _carried_checklist(data['checklist_id'], service.provider_id, service.project_name,
                                                service.sphere_id)
            if wrong:
                return jsonify({'message': wrong}), 400
            if carried != service.checklist_id:
                edits['checklist_id'] = carried
        kind_after = edits.get('kind', service.kind)
        if 'event_id' in said:
            linked, wrong = _linked_event(data['event_id'], kind_after, user_id)
            if wrong:
                return jsonify({'message': wrong}), 400
            if linked != service.event_id:
                edits['event_id'] = linked
        elif service.event_id and kind_after != HELP:
            edits['event_id'] = None            # no longer about help: the link goes with it
        if not edits and said:
            return jsonify({'message': 'Opening updated', 'versioned': False,
                            'service': service.to_dict(include_image=False)}), 200
        if not edits:
            return jsonify({'message': 'No editable fields provided'}), 400

        if Service.has_related_exchange(service_uuid):
            # An exchange has started from this version — freeze it and branch a
            # new current version rather than mutating what the exchange links to.
            new_service = Service.create_version(service, edits)
            if new_service.event_id:
                events.link_opening(new_service.event_id, new_service.service_id)
            return jsonify({'message': 'A new version of the opening was created',
                            'versioned': True,
                            'service': new_service.to_dict(include_image=False)}), 200

        Service.update_in_place(service_uuid, edits)
        updated = Service.get_by_id(service_uuid)
        if updated.event_id and updated.event_id != service.event_id:
            events.link_opening(updated.event_id, service_uuid)
        return jsonify({'message': 'Opening updated', 'versioned': False,
                        'service': updated.to_dict(include_image=False)}), 200
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in edit_opening: {e}")
        return jsonify({'message': 'Internal server error'}), 500


def _page_of_openings(viewer):
    """GET /api/openings?limit=…: a page from the openings feed, filtered on the way (app/utils/openings_feed.py)."""
    args = request.args
    try:
        limit = int(args.get('limit'))
        before = openings_feed.parse_cursor(args.get('before'))
        near = int(args['km']) if args.get('km') else None
    except (TypeError, ValueError):
        return jsonify({'message': 'That page is not there.'}), 400
    only = None
    if args.get('sphere'):
        only = as_uuid(args['sphere'])
        if not only:
            return jsonify({'message': 'That sphere is not there.'}), 400
    sight = Sight(viewer)
    kind, words = args.get('type'), (args.get('q') or '').strip().lower()
    loans, demo = args.get('loans') in ('1', 'true', 'yes'), args.get('demo')
    about = args.get('kind')
    if about and about not in (*KINDS, 'things'):
        return jsonify({'message': 'Help, give, lend or things.'}), 400
    origin = places.of_person(viewer) if near else None
    if near and not origin:
        return jsonify({'openings': [], 'next': None, 'no_place': True}), 200
    spheres_at = places.sphere_places() if near else {}

    def keep(s):
        if kind in ('offer', 'need') and s.type != kind:
            return False
        if loans and not s.borrow:
            return False
        if about == 'things' and s.kind not in (GIVE, LEND):
            return False
        if about in KINDS and s.kind != about:
            return False
        if demo in ('real', 'demo') and bool(is_demo_sphere(s.sphere_id)) != (demo == 'demo'):
            return False
        if near:
            far = places.how_far(origin, s.place, spheres_at.get(s.sphere_id))
            if not far or far['km'] > near:
                return False
        if words:
            said = (s.title, s.description, s.provider_name, getattr(s, 'acting_user_name', None), s.project_name,
                    places.label_of(s.place))
            if not any(words in (f or '').lower() for f in said):
                return False
        return True

    found, carry_on = openings_feed.page(sight, limit, before, keep, only)
    ctx = _ListContext(viewer, ids=[s.service_id for s in found], sight=sight)
    return jsonify({'openings': [_enrich_service(s, viewer, ctx=ctx) for s in found], 'next': carry_on}), 200


@validate_session
def get_services(user_id=None):
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        viewer = uuid.UUID(str(user_id)) if user_id else None
        if request.args.get('limit'):
            return _page_of_openings(viewer)
        ctx = _ListContext(viewer)
        services = []
        for s in Service.get_all():
            # Frozen historical versions (superseded by a newer edit) never
            # appear in the marketplace — only the current version does.
            if not s.is_current:
                continue
            is_provider = ctx.is_party(s)

            # A single opening disappears from the marketplace once it has been
            # confirmed (status advanced past Accepted). Its participants still
            # reach the exchange from their meaning trail. A cancelled opening
            # is withdrawn from the marketplace for everyone (its page stays
            # reachable by link).
            if s.status == 'Cancelled':
                continue
            if s.cadence != 'perpetual' and s.status in ('In Progress', 'Completed'):
                continue

            # Sphere-scoped openings are only visible to that sphere's members
            # and those of the spheres it was shared with (a member sees their
            # own opening regardless). Standalone openings (no sphere_id) remain
            # visible to everyone. Platform admins see all.
            if not is_provider and not ctx.sight.opening(s):
                continue

            services.append(_enrich_service(s, viewer, ctx=ctx))
        # Newest first: the table's own order is by partition-key token, which
        # reads as random to a person browsing the marketplace.
        services.sort(key=lambda d: d.get('created_at') or '', reverse=True)
        logger.info(f"Retrieved {len(services)} services")
        return jsonify(services), 200
    except Exception as e:
        logger.error(f"Error in get_services: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@optional_session
def get_service(service_id, user_id=None):
    """Single-opening fetch for the detail page. Visible to anyone who could
    see it in the list (sphere members / provider), or once it's already
    progressed past the marketplace (its own participants still reach it).
    Anyone else - signed out, or in another sphere - gets what a direct link
    shows (app/utils/links.py), unless its sphere keeps links for members."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404

        viewer = as_uuid(user_id)
        if viewer is not None and (Sight(viewer).opening(service) or _is_party(service, viewer)
                                   or Service.acceptance_for_actor(service_uuid, viewer)):   # whoever took it up still reaches it
            return jsonify(_enrich_service(service, viewer, include_exchanges=True)), 200
        if links.open_to_links(service.sphere_id):
            return jsonify(links.outside_opening(service)), 200
        if viewer is None:
            return jsonify({'message': 'Sign in to see this opening', 'sign_in': True}), 401
        return jsonify({'message': 'Not authorized to view this opening'}), 403
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in get_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def accept_service(service_id, user_id=None):
    """Step 1 of two — the recipient signals acceptance. This records a pending
    acceptance; the exchange is only created once the provider confirms.

    A human may accept on behalf of an alliance or project they manage by
    passing `acting_as_id`: the entity becomes the accepter (and the party in
    the resulting exchange), with the human recorded as having acted for it.
    The acting entity must belong to the opening's sphere when the opening is
    sphere-scoped — an entity can only act inside spheres it's part of."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        if _is_party(service, user_id):
            return jsonify({'message': 'You cannot accept your own opening'}), 400
        if not Sight(user_id).opening(service):
            return jsonify({'message': "Join this opening's sphere first"}), 403
        # A single opening stays open to everyone until the provider confirms one
        # acceptance (which moves it to 'In Progress' and out of the marketplace);
        # only then — or if completed/cancelled — is it closed to new accepters.
        if service.status in ('Completed', 'Cancelled') or \
                (service.cadence != 'perpetual' and service.status == 'In Progress'):
            return jsonify({'message': 'This opening is no longer open'}), 409

        # Optionally accept "as" an alliance/project the caller manages.
        if safety.between(user_id, getattr(service, 'acting_user_id', None) or service.provider_id):
            return jsonify({'message': "You can't take up this opening."}), 403
        data = request.get_json(silent=True) or {}
        acting_as_id = data.get('acting_as_id')
        acting_user_id = None
        acting_user_name = None
        if acting_as_id:
            info = get_entity_info(acting_as_id)
            if not info or info['kind'] not in ('alliance', 'project'):
                return jsonify({'message': 'You can only accept as an alliance or project'}), 400
            if str(acting_as_id) == str(service.provider_id):
                return jsonify({'message': 'This entity posted the opening — it can\'t accept it'}), 400
            if not can_manage_entity(acting_as_id, user_id):
                return jsonify({'message': 'Not authorized to accept on behalf of this entity'}), 403
            # The entity must be within the opening's sphere (if it has one), or one it was shared with.
            if service.sphere_id and not ({str(service.sphere_id), *(str(i) for i in service.shared_with)}
                                          & entity_sphere_ids(acting_as_id)):
                return jsonify({'message': f"This {info['kind']} isn't part of the opening's sphere"}), 400
            accepter_uuid = uuid.UUID(str(acting_as_id))
            accepter_name = info['name']
            acting_user_id = uuid.UUID(str(user_id))
            actor = User.get(str(user_id))
            if actor:
                acting_user_name = f"{actor.name or ''} {actor.surname or ''}".strip() or 'A member'
        else:
            accepter_uuid = uuid.UUID(str(user_id))
            accepter = User.get(str(user_id))
            if not accepter:
                return jsonify({'message': 'User not found'}), 404
            accepter_name = f"{accepter.name or ''} {accepter.surname or ''}".strip() or 'A member'

        # What it asks of whoever takes it up: each item ticked, by the person acting.
        asks = requirements.items_for(service)
        ticked = requirements.check_ticks(data.get('ticks', []))
        if ticked is None:
            return jsonify({'message': 'Ticks are a list of the items ticked.'}), 400
        unticked = requirements.unticked(asks, ticked)

        # One acceptance per actor. The opening is NOT locked here — it stays
        # available to others until the provider confirms one of the pending
        # acceptances (see confirm_service).
        existing = Service.acceptance_for_actor(service_uuid, uuid.UUID(str(user_id)))
        if existing:
            # Sent again with ticks: what it asks changed since, and the new items are ticked now.
            if existing['status'] == 'pending' and asks and 'ticks' in data:
                if unticked:
                    return jsonify({'message': 'Tick each item first.', 'missing': unticked}), 400
                take_part = uuid.UUID(existing['take_part_id']) if existing.get('take_part_id') else None
                if not take_part:
                    take_part = requirements.new_take_part()
                    Service.set_take_part(service_uuid, uuid.UUID(existing['accepter_id']), take_part)
                requirements.record(take_part, user_id, service_uuid, asks, ticked)
                checklists.note(service, take_part, user_id)
                existing = Service.acceptance_for_actor(service_uuid, uuid.UUID(str(user_id)))
            msg = 'Already confirmed' if existing['status'] == 'confirmed' else 'Awaiting confirmation'
            return jsonify({'message': msg, 'acceptance': existing}), 200
        if asks and 'ticks' not in data:
            # An app from before requirements can't show them.
            return jsonify({'message': requirements.OLD_APP, 'missing': unticked}), 409
        if unticked:
            return jsonify({'message': 'Tick each item first.', 'missing': unticked}), 400

        take_part = requirements.new_take_part()
        Service.record_acceptance(service_uuid, accepter_uuid, accepter_name,
                                  acting_user_id=acting_user_id, acting_user_name=acting_user_name,
                                  take_part_id=take_part)
        requirements.record(take_part, user_id, service_uuid, asks, ticked)
        checklists.note(service, take_part, user_id)

        # Notify whoever can actually read a notification: for an opening
        # posted as an entity, that's the human who acted on its behalf
        # (acting_user_id), not the entity's own id — an entity has no inbox.
        notify_target = getattr(service, 'acting_user_id', None) or service.provider_id
        Notification.create(
            user_id=notify_target, actor_id=user_id, actor_name=accepter_name,
            type_='opening_accepted',
            message=f'{accepter_name} wants to accept your opening "{service.title}"',
            link=f'/opening?id={service_id}',
        )

        logger.info(f"Opening {service_id} accepted (pending) by {user_id} as {accepter_uuid}")
        return jsonify({
            'message': 'Acceptance recorded — awaiting the provider\'s confirmation',
            'status': 'pending',
        }), 200
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in accept_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def confirm_service(service_id, user_id=None):
    """Step 2 of two — the provider confirms a pending acceptance, which creates
    the exchange between the two of them. Single openings then leave the list."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        data = request.get_json() or {}
        accepter_id = data.get('accepter_id')
        if not accepter_id:
            return jsonify({'message': 'accepter_id is required'}), 400
        accepter_uuid = uuid.UUID(str(accepter_id))

        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        if not _is_provider_or_manager(service, user_id):
            return jsonify({'message': 'Only the provider can confirm acceptances'}), 403

        acceptance = Service.get_acceptance(service_uuid, accepter_uuid)
        if not acceptance:
            return jsonify({'message': 'No such acceptance'}), 404
        # Confirming is the providing side's consent. A platform admin may
        # manage any opening, but must not confirm their own acceptance - that
        # would start an exchange the provider never agreed to.
        if str(user_id) in (str(acceptance['accepter_id']), str(acceptance.get('acting_user_id'))):
            return jsonify({'message': "You can't confirm your own acceptance - the provider confirms it"}), 403
        if acceptance['status'] == 'confirmed':
            return jsonify({'message': 'Already confirmed',
                            'exchange_id': acceptance['exchange_id']}), 200
        # Every item it asks now must be ticked, including any added since they accepted.
        unticked = requirements.missing(requirements.items_for(service), acceptance.get('take_part_id'))
        if unticked:
            who = acceptance.get('acting_user_name') or acceptance['accepter_name'] or 'They'
            return jsonify({'message': f"{who} hasn't ticked everything this opening asks yet: {'; '.join(unticked)}.",
                            'missing': unticked}), 409

        # Two concurrent confirms must not both create an exchange: a single
        # opening is claimed atomically (LWT) before anything else happens, and
        # the acceptance itself is claimed the same way.
        if service.cadence != 'perpetual' and not Service.claim_single(service_uuid):
            return jsonify({'message': 'This opening has already been confirmed for someone else'}), 409
        if not Service.claim_confirmation(service_uuid, accepter_uuid):
            if service.cadence != 'perpetual':
                Service.reopen(service_uuid)
            return jsonify({'message': 'This acceptance was already handled'}), 409

        # The exchange shows the opening's banner: the same stored object when
        # it is in the bucket, else a copy of the bytes.
        picture = Service.image_object_of(service_uuid)
        picture, picture_bytes = evidence.inherited(
            {'source_service_id': service_uuid, 'user_id': service.provider_id, 'other_user_id': accepter_uuid},
            picture, None if picture else Service.get_image(service_uuid))
        exchange_id = MeaningTrail.create_for_opening(
            initiator_id=service.provider_id,
            other_user_id=accepter_uuid,
            other_user_name=acceptance['accepter_name'],
            description=service.title,
            project_name=service.project_name,
            acting_user_id=getattr(service, 'acting_user_id', None),
            acting_user_name=getattr(service, 'acting_user_name', None),
            long_description=getattr(service, 'description', None),
            image_object=picture,
            image=picture_bytes,
            # When the opening was accepted on behalf of an entity, carry the
            # human who accepted through to the exchange's recipient side.
            recipient_acting_user_id=acceptance.get('acting_user_id'),
            recipient_acting_user_name=acceptance.get('acting_user_name'),
            source_service_id=service_uuid,
            take_part_id=acceptance.get('take_part_id'),
        )
        if not exchange_id:
            # Roll the claims back so the provider can retry.
            Service.release_confirmation(service_uuid, accepter_uuid)
            if service.cadence != 'perpetual':
                Service.reopen(service_uuid)
            return jsonify({'message': 'Failed to create exchange'}), 500

        Service.mark_confirmed(service_uuid, accepter_uuid, exchange_id)

        confirmer = User.get(str(user_id))
        confirmer_name = (f"{confirmer.name or ''} {confirmer.surname or ''}".strip() or 'A member') if confirmer else service.provider_name
        # Notify the human on the accepter side — the one who acted for the
        # entity if it was an entity acceptance, else the accepter directly.
        notify_accepter = acceptance.get('acting_user_id') or accepter_uuid
        Notification.create(
            user_id=notify_accepter, actor_id=user_id, actor_name=confirmer_name,
            type_='opening_confirmed',
            message=f'Your acceptance of "{service.title}" was confirmed — the exchange has started',
            link=f'/exchange?id={exchange_id}',
        )

        logger.info(f"Opening {service_id} confirmed for {accepter_id}, exchange {exchange_id}")
        return jsonify({'message': 'Confirmed', 'exchange_id': str(exchange_id)}), 200
    except ValueError:
        return jsonify({'message': 'Invalid id'}), 400
    except Exception as e:
        logger.error(f"Error in confirm_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def reject_service(service_id, user_id=None):
    """The provider declines a pending acceptance - or the accepting side takes
    its own back. The acceptance is removed and, for a single opening, the
    opening reopens for others."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        data = request.get_json() or {}
        accepter_id = data.get('accepter_id')
        if not accepter_id:
            return jsonify({'message': 'accepter_id is required'}), 400
        accepter_uuid = uuid.UUID(str(accepter_id))

        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404

        acceptance = Service.get_acceptance(service_uuid, accepter_uuid)
        # Whoever accepted may change their mind before it is confirmed: the
        # person, the human who accepted for a group, or that group's managers.
        # Without this the only way out was the provider declining it (or an
        # admin withdrawing the whole opening).
        retracting = acceptance is not None and (
            str(accepter_uuid) == str(user_id)
            or acceptance.get('acting_user_id') == str(user_id)
            or can_manage_entity(accepter_uuid, user_id, include_platform_admin=False))
        if not retracting and not _is_provider_or_manager(service, user_id):
            return jsonify({'message': 'Only the provider can decline an acceptance'}), 403
        if not acceptance:
            return jsonify({'message': 'No such acceptance'}), 404
        if acceptance['status'] == 'confirmed':
            return jsonify({'message': 'This acceptance is already confirmed'}), 409

        Service.remove_acceptance(service_uuid, accepter_uuid)
        if service.cadence != 'perpetual':
            Service.reopen(service_uuid)

        # "X wants to accept your opening" no longer holds; a declined
        # accepter hears about it (they used to be left waiting).
        provider_human = getattr(service, 'acting_user_id', None) or service.provider_id
        accepter_human = acceptance.get('acting_user_id') or acceptance['accepter_id']
        link = f'/opening?id={service_id}'
        Notification.withdraw(provider_human, 'opening_accepted', link, actor_id=accepter_human)
        if not retracting:
            decliner = User.get(str(user_id))
            decliner_name = (f"{decliner.name or ''} {decliner.surname or ''}".strip() if decliner else '') or 'The provider'
            Notification.create(
                user_id=accepter_human, actor_id=user_id, actor_name=decliner_name,
                type_='opening_declined',
                message=f'{decliner_name} declined your acceptance of "{service.title}"',
                link=link,
            )

        logger.info(f"Opening {service_id} acceptance by {accepter_id} "
                    f"{'taken back' if retracting else 'declined'}")
        return jsonify({'message': 'Acceptance taken back' if retracting else 'Acceptance declined'}), 200
    except ValueError:
        return jsonify({'message': 'Invalid id'}), 400
    except Exception as e:
        logger.error(f"Error in reject_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def cancel_service(service_id, user_id=None):
    """Withdraw an opening. The provider (or a manager of the providing entity,
    or a platform admin) may cancel a current opening that hasn't been taken
    into an exchange yet: it leaves the marketplace, anyone with a pending
    acceptance is told, and a single opening cannot be confirmed any more. A
    perpetual opening that already spawned exchanges can still be closed to
    new acceptances this way; those exchanges are untouched."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        if not _can_manage(service, user_id):
            return jsonify({'message': 'Only the provider can cancel this opening'}), 403
        if not service.is_current:
            return jsonify({'message': 'This is a past version and cannot be cancelled'}), 409
        if service.status == 'Cancelled':
            return jsonify({'message': 'Already cancelled', 'status': 'Cancelled'}), 200
        if service.status == 'Completed' or (service.cadence != 'perpetual' and service.status == 'In Progress'):
            return jsonify({'message': 'This opening is already in an exchange — cancel the exchange instead'}), 409

        if not Service.cancel(service_uuid):
            return jsonify({'message': 'This opening was just confirmed for someone and can no longer be cancelled'}), 409

        canceller = User.get(str(user_id))
        canceller_name = (f"{canceller.name or ''} {canceller.surname or ''}".strip() or 'A member') if canceller else service.provider_name
        # Pending accepters are waiting on a confirmation that will never come.
        for a in Service.acceptances(service_uuid, status='pending'):
            Service.remove_acceptance(service_uuid, uuid.UUID(a['accepter_id']))
            notify = a.get('acting_user_id') or a['accepter_id']
            Notification.create(
                user_id=notify, actor_id=user_id, actor_name=canceller_name,
                type_='opening_cancelled',
                message=f'The opening "{service.title}" you accepted was withdrawn',
                link=f'/opening?id={service_id}',
            )
        logger.info(f"Opening {service_id} cancelled by {user_id}")
        return jsonify({'message': 'Opening cancelled', 'status': 'Cancelled'}), 200
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in cancel_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def like_service(service_id, user_id=None):
    """Toggle the current user's like on an opening. Returns {liked, likes}."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        # Prefer an explicit target state ({"liked": true|false}) so a retried
        # request is idempotent; fall back to toggling for older clients.
        data = request.get_json(silent=True) or {}
        adding = data['liked'] if isinstance(data.get('liked'), bool) else \
            not Service.is_liked_by(service_uuid, uuid.UUID(str(user_id)))
        # Appreciation is a signal from others; your own doesn't count (an old
        # self-like can still be taken off).
        if adding and _is_party(service, user_id):
            return jsonify({'message': "You can't appreciate your own opening"}), 403
        sight = Sight(user_id)
        if adding and not sight.opening(service):
            return jsonify({'message': "Join this opening's sphere first"}), 403
        if isinstance(data.get('liked'), bool):
            liked, count = Service.set_like(service_uuid, uuid.UUID(str(user_id)), data['liked'])
        else:
            liked, count = Service.toggle_like(service_uuid, uuid.UUID(str(user_id)))
        by = Service.likers(service_uuid)
        if _is_outsider(service, sight, _is_party(service, user_id)):
            by = [p for p in by if p['id'] == str(user_id)]
        return jsonify({'liked': liked, 'likes': count, 'liked_by': by}), 200
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in like_service: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def share_service(service_id, user_id=None):
    """{sphere_ids}: every sphere it is shared with, beside its own."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    key = as_uuid(service_id)
    service = Service.get_by_id(key) if key else None
    if not service:
        return jsonify({'message': 'Opening not found'}), 404
    if not _can_manage(service, user_id):
        return jsonify({'message': 'Only whoever runs this opening can share it.'}), 403
    if not service.is_current:
        return jsonify({'message': "This is a past version and can't be shared."}), 409
    data = request.get_json(silent=True)
    shared, refused = _shared_spheres(Sight(user_id), service.sphere_id,
                                      data.get('sphere_ids') if isinstance(data, dict) else None,
                                      already=service.shared_with)
    if refused:
        return jsonify({'message': refused[0]}), refused[1]
    if shared - service.shared_with and not _is_party(service, user_id):
        # An administrator takes things out; where someone's opening appears is theirs to choose.
        return jsonify({'message': 'Only whoever runs this opening can share it further.'}), 403
    Service.share(key, shared)
    invalidate_index()
    return jsonify(_enrich_service(Service.get_by_id(key), as_uuid(user_id), include_exchanges=True)), 200


def get_service_image(service_id):
    """Serve an opening's banner image for <img src>. Public + cacheable —
    keeps the blob out of the openings list JSON (loaded lazily per card)."""
    try:
        return entity_image_response(Service.get_image(uuid.UUID(service_id)))
    except (ValueError, TypeError):
        return ('', 404)
    except Exception as e:
        logger.error(f"Error in get_service_image: {e}")
        return ('', 404)


@validate_session
def update_service_image(service_id, user_id=None):
    """Set the opening's banner image — the provider, or a human managing the
    entity that provided it, can do this from the opening's own page."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        service_uuid = uuid.UUID(service_id)
        service = Service.get_by_id(service_uuid)
        if not service:
            return jsonify({'message': 'Opening not found'}), 404
        if not _is_provider_or_manager(service, user_id):
            return jsonify({'message': 'Not authorized to manage this opening'}), 403
        image_file = request.files.get('image')
        if not image_file:
            return jsonify({'message': 'image file is required'}), 400
        image_bytes = image_file.read()
        if not is_supported_image(image_bytes):
            return jsonify({'message': 'Unsupported image format (use JPEG, PNG, GIF or WebP)'}), 400
        Service.set_image(service_uuid, image_bytes)
        return jsonify({'message': 'Image updated'}), 200
    except ValueError:
        return jsonify({'message': 'Invalid opening id'}), 400
    except Exception as e:
        logger.error(f"Error in update_service_image: {e}")
        return jsonify({'message': 'Internal server error'}), 500
