import logging
from flask import request, jsonify, current_app as app
from app.models.spheres import Sphere
from app.models.value_card import ValueCard
from app.utils.permissions import can_manage_entity, is_platform_admin
from app.utils.validation import is_supported_image, entity_image_response
from app.middleware.session_middleware import validate_session
from app.utils.access import Sight, group_without_people, without_people
from app.utils.demo import is_agent
from app.utils import links, places
import uuid

logger = logging.getLogger(__name__)


@validate_session
def create_sphere(user_id=None):
    if request.method == 'OPTIONS':
        response = app.make_default_options_response()
        return response, 200

    try:
        # Same rules as alliances and projects: a name is required, and an
        # image only arrives as a validated multipart upload. (A request with
        # no Content-Type used to 500 here, and a nameless sphere was stored.)
        image = None
        if request.content_type and 'multipart/form-data' in request.content_type:
            data = request.form
            image_file = request.files.get('image')
            if image_file:
                image = image_file.read()
                if not is_supported_image(image):
                    return jsonify({'message': 'Unsupported image format (use JPEG, PNG, GIF or WebP)'}), 400
        else:
            data = request.get_json(silent=True) or {}

        if not (data.get('name') or '').strip():
            return jsonify({'message': 'Sphere name is required'}), 400

        logger.info(f"Creating new sphere by user_id: {user_id}")
        
        # Ensure user_id is a UUID
        user_id = uuid.UUID(str(user_id))
        
        # Create new sphere
        new_sphere = Sphere.create(
            data={
                'name': data.get('name').strip(),
                'description': data.get('description'),
                'meaning_graph': data.get('meaning_graph'),
                'location': data.get('location'),
                'image': image
            },
            admin1=user_id
        )
        
        if new_sphere:
            logger.info(f"Successfully created new sphere with sphere_id: {new_sphere.sphere_id}")
            response = jsonify(new_sphere.to_dict())
            return response, 201
        else:
            logger.error("Failed to create new sphere")
            response = jsonify({'message': 'Failed to create new sphere'})
            return response, 400

    except Exception as e:
        logger.error(f"Error in create_sphere: {str(e)}")
        response = jsonify({'message': 'Internal server error'})
        return response, 500

@validate_session
def get_spheres(user_id=None):
    """Every sphere (they're discoverable so people can join), with members
    and current value cards embedded - no per-card follow-up requests."""
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        spheres = Sphere.get_all()
        cards = ValueCard.get_for_users([s.sphere_id for s in spheres])
        out = []
        sight = Sight(user_id)
        origin = places.of_person(user_id)
        for sp in spheres:
            listed = sight.people_of(sp)
            d = sp.to_dict(include_members=listed, include_image=False)
            if not listed:
                d = without_people({**d, 'members': []})
            d['participant_names'] = [m['name'] for m in d['members']]
            d['value_cards'] = [c.to_dict() for c in cards.get(sp.sphere_id, [])]
            d['distance'] = places.how_far(origin, sp.place)
            out.append(d)
        return jsonify(out), 200
    except Exception as e:
        logger.error(f"Error in get_spheres: {e}")
        return jsonify({'message': 'Internal server error'}), 500


@validate_session
def update_sphere_governance(sphere_id, user_id=None):
    """Update a sphere's governance flags from its management page.

    - `is_public` (logged-out visitors can view the sphere's activity) may be
      set by anyone who can manage the sphere — its admin or a platform admin.
    - `is_sandbox` (auto-enroll every new user) is a platform-wide decision, so
      only platform administrators may set it.
    """
    if request.method == 'OPTIONS':
        return app.make_default_options_response(), 200
    try:
        sphere_uuid = uuid.UUID(sphere_id)
        data = request.get_json(silent=True) or {}

        is_public = data.get('is_public')
        is_sandbox = data.get('is_sandbox')

        if is_public is not None and not can_manage_entity(sphere_uuid, user_id):
            return jsonify({'message': 'Not authorized to manage this sphere'}), 403
        if is_sandbox is not None and not is_platform_admin(user_id):
            return jsonify({'message': 'Only a platform administrator can make a sphere a sandbox'}), 403

        Sphere.set_governance(
            sphere_uuid,
            is_sandbox=None if is_sandbox is None else bool(is_sandbox),
            is_public=None if is_public is None else bool(is_public))
        updated = Sphere.get_by_id(sphere_uuid)
        return jsonify({'message': 'Governance updated',
                        'is_sandbox': updated.is_sandbox if updated else False,
                        'is_public': updated.is_public if updated else False}), 200
    except ValueError:
        return jsonify({'message': 'Invalid sphere id'}), 400
    except Exception as e:
        logger.error(f"Error in update_sphere_governance: {str(e)}")
        return jsonify({'message': 'Internal server error'}), 500


def get_public_sphere(sphere_id):
    """Public, no-auth view of a sphere (app/utils/links.py): what it is for
    anyone with the link unless it keeps links for its members; its projects,
    alliances and openings too when it is public; and its people as well when
    it is a demo sphere (they are AI personas)."""
    try:
        sphere = Sphere.get_by_id(sphere_id)
        if not sphere or not links.open_to_links(sphere.sphere_id):
            return jsonify({'message': 'This sphere is not public'}), 404

        # Imported here to avoid a heavy import graph at module load.
        from app.models.project import Project
        from app.models.alliance import Alliance
        from app.models.openings import Service

        sid = sphere.sphere_id
        in_demo = bool(sphere.is_demo)
        if in_demo:
            d = {**sphere.to_dict(include_image=False), 'members': sphere.members_list(), 'is_public': True}
        else:
            # Signed-out visitors see what happens in the sphere, not who is in it.
            d = without_people({**sphere.to_dict(include_image=False), 'members': []})
        d['outside'] = True
        if not sphere.is_public and not in_demo:
            # Open to links only: what it is, not what happens in it.
            d['project_count'] = len(sphere.projects or [])
            d['alliance_count'] = len(sphere.alliances or [])
            return jsonify(d), 200

        hide = (lambda g: g) if in_demo else group_without_people
        d['project_list'] = [
            hide(p.to_dict(include_image=False)) for p in Project.get_all()
            if getattr(p, 'sphere_id', None) == sid]
        d['alliance_list'] = [
            hide(a.to_dict(include_image=False)) for a in Alliance.get_all()
            if getattr(a, 'sphere_id', None) == sid]
        d['openings'] = [
            # The demo and its personas are labelled for visitors as for members.
            {**s.to_dict(include_image=False), 'is_demo': in_demo,
             'provider_is_agent': is_agent(getattr(s, 'acting_user_id', None) or s.provider_id)}
            for s in Service.get_all()
            if getattr(s, 'sphere_id', None) == sid and s.is_current
            and (s.cadence == 'perpetual' or s.status not in ('In Progress', 'Completed'))]
        return jsonify(d), 200
    except ValueError:
        return jsonify({'message': 'Invalid sphere id'}), 400
    except Exception as e:
        logger.error(f"Error in get_public_sphere: {str(e)}")
        return jsonify({'message': 'Internal server error'}), 500
