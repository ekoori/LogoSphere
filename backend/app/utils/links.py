# What a direct link shows to someone outside: a signed-out visitor, a member
# of another sphere, and the social networks that fetch a link to draw its
# preview. The one place that decides it (app/utils/access.py decides what
# members see).
#
#   A sphere that keeps links for members (spheres.link_policy = 'members'):
#       nothing of it, or of the openings, alliances and projects in it.
#   Any other sphere: what a thing is - its name, words, picture, place and
#       value cards, and how many people are in it - never who. A public
#       sphere (is_public) also shows its activity, as before.
#   A demo sphere: everything, people included. They are AI personas, and
#       their profiles open without a sign-in too.
#   Something in no sphere: as any other sphere.
#
# Meaning Trails and real people's profiles always need a sign-in.
from app.db import session
from app.utils import demo
from app.utils.access import as_uuid

LINK_POLICIES = ('anyone', 'members')
DEFAULT_POLICY = 'anyone'


def _sphere_row(sphere_id):
    key = as_uuid(sphere_id)
    if key is None:
        return None
    return session.execute('SELECT is_public, is_demo, link_policy FROM spheres WHERE sphere_id = %s', [key]).one()


def open_to_links(sphere_id):
    """Whether a link to something in this sphere (or to the sphere itself)
    shows what it is to anyone. True for things in no sphere."""
    if not sphere_id:
        return True
    row = _sphere_row(sphere_id)
    if row is None:
        return False
    if row.is_demo or row.is_public:
        return True
    return (row.link_policy or DEFAULT_POLICY) != 'members'


def shows_people(sphere_id):
    """Who is in it, too: only demo spheres."""
    return bool(sphere_id) and demo.is_demo_sphere(as_uuid(sphere_id))


def person_is_open(user_id):
    """A profile anyone may open: an AI persona's."""
    key = as_uuid(user_id)
    return key is not None and demo.is_agent(key)


# The parts of an opening an outsider sees. Who posted it, who took it up and
# its exchanges are left out, as are its documents, checklist and event (each
# has its own rules).
OPENING_FIELDS = (
    'id', 'service_id', 'type', 'title', 'description', 'sphere_id', 'spheres', 'status', 'values', 'likes',
    'project_name', 'image_key', 'cadence', 'created_at', 'location', 'image_is_ai', 'has_image', 'version',
    'is_current', 'replaces_service_id', 'borrow', 'kind', 'time_commitment', 'requirements',
)
OPENING_PEOPLE = ('provider', 'provider_id', 'acting_user_id', 'acting_user', 'accepted_by', 'accepted_by_name')


def outside_opening(service):
    """An opening as an outsider sees it; the caller has checked open_to_links."""
    d = service.to_dict(include_image=False)
    out = {key: d.get(key) for key in OPENING_FIELDS}
    in_demo = shows_people(service.sphere_id)
    if in_demo:
        out.update({key: d.get(key) for key in OPENING_PEOPLE})
        out['provider_is_agent'] = demo.is_agent(as_uuid(getattr(service, 'acting_user_id', None) or service.provider_id))
    out.update(is_demo=in_demo, outside=True, exchanges=[], shared_with=[])
    return out


def outside_person(user_id):
    """An AI persona's profile for a signed-out visitor, with the openings it
    has up in demo spheres; None when there is no such persona."""
    from app.models.openings import Service
    from app.models.user import User
    if not person_is_open(user_id):
        return None
    user = User.get(str(user_id))
    if not user:
        return None
    key = as_uuid(user_id)
    openings = []
    for s in Service.get_all():
        if key not in (s.provider_id, getattr(s, 'acting_user_id', None)) or not s.is_current:
            continue
        if not shows_people(s.sphere_id):
            continue
        openings.append({**s.to_dict(include_image=False), 'is_demo': True, 'provider_is_agent': True})
    return {
        'user_id': str(user.user_id), 'name': user.name, 'surname': user.surname, 'location': user.location,
        'has_picture': bool(user.has_picture), 'is_agent': True, 'is_platform_admin': False,
        'is_following': False, 'blocked': False, 'can_message': False, 'outside': True,
        'openings': openings,
    }
