"""Checklists (app/utils/checklists.py):

  GET    /api/groups/<group_id>/checklists     an alliance's or project's checklists (a sphere has none)
  POST   /api/groups/<group_id>/checklists     {title, items}: make one (the group's managers)
  PATCH  /api/checklists/<checklist_id>        {title?, items?}: change it (the group's managers)
  DELETE /api/checklists/<checklist_id>        remove it (the group's managers); openings stop carrying it
  GET    /api/groups/<group_id>/ticks          who ticked the group's checklists, newest first (its managers;
                                               ?before= the `next` of the page before)
"""
from datetime import datetime

from flask import current_app as app, jsonify, request

from app.middleware.session_middleware import validate_session
from app.routes.documents import may_read
from app.utils import checklists, groups, requirements
from app.utils.names import resolve_user_names
from app.utils.permissions import can_manage_entity

NOT_FOUND = {'message': 'Checklist not found'}


def _options():
    return app.make_default_options_response(), 200


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _may_write(group, user_id):
    return group.kind in checklists.KINDS and can_manage_entity(group.id, user_id)


@validate_session
def list_checklists(group_id, user_id=None):
    group = groups.find(group_id)
    if not group:
        return jsonify({'message': 'Group not found'}), 404
    if not may_read(group, user_id):
        return jsonify({'message': "Join this group's sphere to see its checklists"}), 403
    found = checklists.of_group(group.id) if group.kind in checklists.KINDS else []
    return jsonify({'checklists': found, 'can_manage': _may_write(group, user_id)}), 200


@validate_session
def create_checklist(group_id, user_id=None):
    if request.method == 'OPTIONS':
        return _options()
    group = groups.find(group_id)
    if not group:
        return jsonify({'message': 'Group not found'}), 404
    if group.kind not in checklists.KINDS:
        return jsonify({'message': 'Checklists belong to an alliance or a project.'}), 400
    if not can_manage_entity(group.id, user_id):
        return jsonify({'message': 'Only those who run it make its checklists.'}), 403
    if group.closed:
        return jsonify({'message': 'This project is closed.'}), 409
    fields, wrong = checklists.clean(_body(), group.id)
    if wrong:
        return jsonify({'message': wrong}), 400
    if checklists.count(group.id) >= checklists.PER_GROUP:
        return jsonify({'message': f'A group keeps at most {checklists.PER_GROUP} checklists. Remove one first.'}), 409
    made = checklists.create(group.id, fields, user_id)
    return jsonify({'checklist': checklists.shown(made)}), 201


def _found(checklist_id, user_id):
    """(checklist, group) the viewer may change, or a response to send."""
    found = checklists.get(checklist_id)
    group = groups.find(found['group_id']) if found else None
    if not found or found['removed'] or not may_read(group, user_id):
        return None, (jsonify(NOT_FOUND), 404)
    if not _may_write(group, user_id):
        return None, (jsonify({'message': 'Only those who run it change its checklists.'}), 403)
    return (found, group), None


@validate_session
def edit_checklist(checklist_id, user_id=None):
    found, refused = _found(checklist_id, user_id)
    if refused:
        return refused
    checklist, group = found
    fields, wrong = checklists.clean(_body(), group.id, was=checklist)
    if wrong:
        return jsonify({'message': wrong}), 400
    return jsonify({'checklist': checklists.shown(checklists.save(checklist, fields, user_id))}), 200


@validate_session
def remove_checklist(checklist_id, user_id=None):
    found, refused = _found(checklist_id, user_id)
    if refused:
        return refused
    checklists.remove(found[0])
    return jsonify({'message': 'Removed. Openings no longer ask for it; ticks already made keep their words.'}), 200


@validate_session
def group_ticks(group_id, user_id=None):
    group = groups.find(group_id)
    if not group:
        return jsonify({'message': 'Group not found'}), 404
    if not _may_write(group, user_id):
        return jsonify({'message': 'Only those who run it see the ticks made for it.'}), 403
    before = request.args.get('before')
    if before:
        try:
            before = datetime.fromisoformat(before.replace('Z', '+00:00')).replace(tzinfo=None)
        except ValueError:
            return jsonify({'message': 'before is a time, as the last page gave it.'}), 400
    rows, more = checklists.ticks_page(group.id, before or None)
    from app.models.openings import Service
    names = resolve_user_names({r['user_id'] for r in rows})
    titles = {}
    for r in rows:
        if r['service_id'] not in titles:
            opening = Service.get_by_id(r['service_id'])
            titles[r['service_id']] = opening.title if opening else None
    shown = [{
        'take_part_id': str(r['take_part_id']),
        'made_at': r['made_at'].isoformat(),
        'opening': {'id': str(r['service_id']), 'title': titles.get(r['service_id'])},
        'person': {'id': str(r['user_id']), 'name': names.get(r['user_id']) or 'A former member'},
        'ticks': requirements.shown(r['take_part_id']),
    } for r in rows]
    return jsonify({'ticks': shown, 'next': more.isoformat() if more else None}), 200


def register(app_):
    checklists.ensure_tables()
    app_.add_url_rule('/api/groups/<group_id>/checklists', view_func=list_checklists, methods=['GET'])
    app_.add_url_rule('/api/groups/<group_id>/checklists', view_func=create_checklist, methods=['POST', 'OPTIONS'])
    app_.add_url_rule('/api/checklists/<checklist_id>', view_func=edit_checklist, methods=['PATCH'])
    app_.add_url_rule('/api/checklists/<checklist_id>', view_func=remove_checklist, methods=['DELETE'])
    app_.add_url_rule('/api/groups/<group_id>/ticks', view_func=group_ticks, methods=['GET'])
