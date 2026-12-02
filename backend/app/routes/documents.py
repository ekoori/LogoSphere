"""Documents (app/utils/documents.py):

  GET    /api/groups/<group_id>/documents     an alliance's or project's documents (a sphere has none)
  POST   /api/groups/<group_id>/documents     {title, body}: write one (the group's managers)
  GET    /api/documents/<document_id>         one, its words as blocks; ?version= an older one
  PATCH  /api/documents/<document_id>         {title?, body?}: a new version (the group's managers)
  DELETE /api/documents/<document_id>         remove it (the group's managers)
"""
from flask import current_app as app, jsonify, request

from app.middleware.session_middleware import validate_session
from app.utils import documents, groups
from app.utils.access import Sight, as_uuid
from app.utils.names import resolve_user_names
from app.utils.permissions import can_manage_entity

NOT_FOUND = {'message': 'Document not found'}


def _options():
    return app.make_default_options_response(), 200


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def may_read(group, user_id):
    """Whoever may see the group: inside its sphere, one of its own, or who runs it."""
    uid = as_uuid(user_id)
    return bool(group) and (Sight(uid).sphere(group.sphere_id) or uid in group.members
                            or can_manage_entity(group.id, uid))


def _may_write(group, user_id):
    return group.kind in documents.KINDS and can_manage_entity(group.id, user_id)


def _shown(doc, group, user_id):
    names = resolve_user_names([doc['made_by']] if doc['made_by'] else [])
    made_by = as_uuid(doc['made_by'])
    return {
        'document': {**doc, 'blocks': documents.blocks(doc['body']),
                     'made_by_name': names.get(made_by) or ('A former member' if made_by else None)},
        'group': groups.summary(group),
        'versions': documents.versions(doc['id']),
        'can_manage': _may_write(group, user_id),
    }


@validate_session
def list_documents(group_id, user_id=None):
    group = groups.find(group_id)
    if not group:
        return jsonify({'message': 'Group not found'}), 404
    if not may_read(group, user_id):
        return jsonify({'message': "Join this group's sphere to see its documents"}), 403
    found = documents.of_group(group.id) if group.kind in documents.KINDS else []
    return jsonify({'documents': found, 'can_manage': _may_write(group, user_id)}), 200


@validate_session
def create_document(group_id, user_id=None):
    if request.method == 'OPTIONS':
        return _options()
    group = groups.find(group_id)
    if not group:
        return jsonify({'message': 'Group not found'}), 404
    if group.kind not in documents.KINDS:
        return jsonify({'message': 'Documents belong to an alliance or a project.'}), 400
    if not can_manage_entity(group.id, user_id):
        return jsonify({'message': 'Only those who run it write its documents.'}), 403
    if group.closed:
        return jsonify({'message': 'This project is closed.'}), 409
    fields, wrong = documents.clean(_body())
    if wrong:
        return jsonify({'message': wrong}), 400
    if documents.count(group.id) >= documents.PER_GROUP:
        return jsonify({'message': f'A group keeps at most {documents.PER_GROUP} documents. Remove one first.'}), 409
    doc = documents.create(group.id, fields, user_id)
    return jsonify(_shown(doc, group, user_id)), 201


def _found(document_id, user_id, version=None):
    """(document, group) the viewer may read, or (None, None)."""
    doc = documents.get(document_id, version)
    group = groups.find(doc['group_id']) if doc else None
    if not doc or doc['removed'] or not may_read(group, user_id):
        return None, None
    return doc, group


@validate_session
def get_document(document_id, user_id=None):
    version = request.args.get('version')
    if version is not None:
        if not version.isdigit():
            return jsonify({'message': 'A version is a number.'}), 400
        version = int(version)
    doc, group = _found(document_id, user_id, version)
    if not doc:
        return jsonify(NOT_FOUND), 404
    return jsonify(_shown(doc, group, user_id)), 200


@validate_session
def edit_document(document_id, user_id=None):
    doc, group = _found(document_id, user_id)
    if not doc:
        return jsonify(NOT_FOUND), 404
    if not _may_write(group, user_id):
        return jsonify({'message': 'Only those who run it change its documents.'}), 403
    fields, wrong = documents.clean(_body(), was=doc)
    if wrong:
        return jsonify({'message': wrong}), 400
    return jsonify(_shown(documents.save(doc, fields, user_id), group, user_id)), 200


@validate_session
def remove_document(document_id, user_id=None):
    doc, group = _found(document_id, user_id)
    if not doc:
        return jsonify(NOT_FOUND), 404
    if not _may_write(group, user_id):
        return jsonify({'message': 'Only those who run it remove its documents.'}), 403
    documents.remove(doc)
    return jsonify({'message': 'Removed. Ticks that named it keep their words.'}), 200


def register(app_):
    documents.ensure_tables()
    app_.add_url_rule('/api/groups/<group_id>/documents', view_func=list_documents, methods=['GET'])
    app_.add_url_rule('/api/groups/<group_id>/documents', view_func=create_document, methods=['POST', 'OPTIONS'])
    app_.add_url_rule('/api/documents/<document_id>', view_func=get_document, methods=['GET'])
    app_.add_url_rule('/api/documents/<document_id>', view_func=edit_document, methods=['PATCH'])
    app_.add_url_rule('/api/documents/<document_id>', view_func=remove_document, methods=['DELETE'])
