"""Checklists: an alliance's or project's list of things to tick before taking part.

Made by the group's managers: a title and up to 20 items, each a short line that may link one of the group's
documents ("I've read the Site safety policy"). An opening of the group may carry one, beside its own items; whoever
takes it up ticks them all (app/utils/requirements.py keeps the ticks). The group's managers see who ticked what, in
a list of their own (group_ticks). A tick is the person's own word, not a check. See
docs/plans/2026-12-02-volunteering-design.md, section 5.
"""
import json
import uuid
from datetime import datetime

from app.db import session
from app.utils import documents
from app.utils.access import as_uuid
from app.utils.requirements import MAX_ITEMS, MAX_WORDS

TITLE_MAX = 120
KINDS = documents.KINDS     # an alliance or a project
PER_GROUP = 50              # checklists a group keeps, removed ones aside
TICKS_PAGE = 30
KEY = 'c:'                  # a checklist item's tick, beside an opening's own item of the same words

DDL = (
    'CREATE TABLE IF NOT EXISTS group_checklists ('
    'group_id uuid, checklist_id uuid, title text, items text, updated_at timestamp, updated_by uuid, '
    'removed_at timestamp, PRIMARY KEY ((group_id), checklist_id))',
    'CREATE TABLE IF NOT EXISTS checklists_by_id (checklist_id uuid PRIMARY KEY, group_id uuid)',
    # The managers' list: each taking-part of an opening that carried one of the group's checklists, newest first.
    'CREATE TABLE IF NOT EXISTS group_ticks ('
    'group_id uuid, made_at timestamp, take_part_id uuid, service_id uuid, user_id uuid, checklist_id uuid, '
    'PRIMARY KEY ((group_id), made_at, take_part_id)) WITH CLUSTERING ORDER BY (made_at DESC, take_part_id ASC)',
)


def ensure_tables():
    for statement in DDL:
        session.execute(statement)


def _tidy(text):
    return ' '.join(text.split())


def clean(data, group_id, was=None):
    """({title, items}, None) or (None, what's wrong). Items are lines, or {words, document_id} where the document
    is one of the group's own. `was`: the checklist being changed."""
    title = data.get('title', was['title'] if was else None)
    items = data.get('items', was['items'] if was else None)
    if not isinstance(title, str) or not isinstance(items, list):
        return None, 'A checklist has a title and a list of items.'
    title = _tidy(title)
    if not title:
        return None, 'Give it a title.'
    if len(title) > TITLE_MAX:
        return None, f'Keep the title under {TITLE_MAX} characters.'
    out, seen = [], set()
    for item in items:
        if isinstance(item, str):
            item = {'words': item}
        if not isinstance(item, dict) or not isinstance(item.get('words'), str):
            return None, 'Each item is a short line.'
        words = _tidy(item['words'])
        if not words or words in seen:
            continue
        if len(words) > MAX_WORDS:
            return None, f'Each item is at most {MAX_WORDS} characters.'
        doc_id = item.get('document_id') or None
        if doc_id is not None:
            doc = documents.get(doc_id) if isinstance(doc_id, str) else None
            if not doc or doc['removed'] or doc['group_id'] != str(group_id):
                return None, "An item links one of this group's own documents."
            doc_id = doc['id']
        seen.add(words)
        out.append({'words': words, 'document_id': doc_id})
    if not out:
        return None, 'Put at least one item on it.'
    if len(out) > MAX_ITEMS:
        return None, f'At most {MAX_ITEMS} items.'
    return {'title': title, 'items': out}, None


# -- storage -----------------------------------------------------------------
def _row(r):
    return {'id': str(r.checklist_id), 'group_id': str(r.group_id), 'title': r.title,
            'items': json.loads(r.items or '[]'),
            'updated_at': r.updated_at.isoformat() if r.updated_at else None,
            'removed': bool(r.removed_at)}


_COLS = 'group_id, checklist_id, title, items, updated_at, removed_at'


def of_group(group_id):
    """The group's checklists, by title, each item with its document's title."""
    rows = session.execute(f'SELECT {_COLS} FROM group_checklists WHERE group_id = %s', [as_uuid(group_id)])
    found = [shown(_row(r)) for r in rows if not r.removed_at]
    return sorted(found, key=lambda c: c['title'].lower())


def count(group_id):
    rows = session.execute('SELECT removed_at FROM group_checklists WHERE group_id = %s', [as_uuid(group_id)])
    return sum(1 for r in rows if not r.removed_at)


def get(checklist_id):
    """The checklist (removed ones say so), or None."""
    cid = as_uuid(checklist_id)
    if not cid:
        return None
    where = session.execute('SELECT group_id FROM checklists_by_id WHERE checklist_id = %s', [cid]).one()
    if not where:
        return None
    row = session.execute(f'SELECT {_COLS} FROM group_checklists WHERE group_id = %s AND checklist_id = %s',
                          [where.group_id, cid]).one()
    return _row(row) if row else None


def create(group_id, fields, user_id):
    cid = uuid.uuid4()
    session.execute('INSERT INTO checklists_by_id (checklist_id, group_id) VALUES (%s, %s)', [cid, as_uuid(group_id)])
    _write(as_uuid(group_id), cid, fields, user_id)
    return get(cid)


def save(checklist, fields, user_id):
    if fields['title'] == checklist['title'] and fields['items'] == checklist['items']:
        return checklist
    _write(uuid.UUID(checklist['group_id']), uuid.UUID(checklist['id']), fields, user_id)
    return get(checklist['id'])


def _write(group_id, cid, fields, user_id):
    session.execute(
        'INSERT INTO group_checklists (group_id, checklist_id, title, items, updated_at, updated_by) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        [group_id, cid, fields['title'], json.dumps(fields['items']), datetime.utcnow(), as_uuid(user_id)])


def remove(checklist):
    session.execute('UPDATE group_checklists SET removed_at = %s WHERE group_id = %s AND checklist_id = %s',
                    [datetime.utcnow(), uuid.UUID(checklist['group_id']), uuid.UUID(checklist['id'])])


# -- as pages and openings show it -------------------------------------------
def shown(checklist):
    """Its items with each linked document's title; a removed document leaves the words alone."""
    items = []
    for item in checklist['items']:
        doc = documents.get(item['document_id']) if item.get('document_id') else None
        live = doc and not doc['removed']
        items.append({'words': item['words'], 'document_id': doc['id'] if live else None,
                      'document_title': doc['title'] if live else None})
    return {'id': checklist['id'], 'group_id': checklist['group_id'], 'title': checklist['title'],
            'items': items, 'updated_at': checklist['updated_at']}


def on_opening(checklist_id):
    """What an opening carries: the checklist and whose it is, or None once it is removed."""
    found = get(checklist_id) if checklist_id else None
    if not found or found['removed']:
        return None
    from app.utils import groups
    group = groups.find(found['group_id'])
    return {**shown(found), 'group_name': group.name if group else None}


def items_to_tick(checklist_id):
    """[{key, words, document_id, document_version}] for app/utils/requirements.py: a linked document's tick says
    which version it was."""
    found = get(checklist_id)
    if not found or found['removed']:
        return []
    out = []
    for item in found['items']:
        doc = documents.get(item['document_id']) if item.get('document_id') else None
        live = doc and not doc['removed']
        out.append({'key': KEY + item['words'], 'words': item['words'],
                    'document_id': uuid.UUID(doc['id']) if live else None,
                    'document_version': doc['version'] if live else None})
    return out


# -- the managers' list of ticks ---------------------------------------------
def note(service, take_part_id, user_id):
    """List this taking-part for the managers of the group whose checklist the opening carries (once; moved when
    the opening changes to another group's checklist)."""
    found = get(service.checklist_id) if getattr(service, 'checklist_id', None) and take_part_id else None
    if not found or found['removed']:
        return
    gid, uid = uuid.UUID(found['group_id']), uuid.UUID(str(user_id))
    row = session.execute('SELECT listed_for, listed_at FROM take_parts_by_user WHERE user_id = %s AND take_part_id = %s',
                          [uid, take_part_id]).one()
    if row and row.listed_for == gid:
        return
    if row and row.listed_for and row.listed_at:
        session.execute('DELETE FROM group_ticks WHERE group_id = %s AND made_at = %s AND take_part_id = %s',
                        [row.listed_for, row.listed_at, take_part_id])
    now = datetime.utcnow()
    session.execute(
        'INSERT INTO group_ticks (group_id, made_at, take_part_id, service_id, user_id, checklist_id) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        [gid, now, take_part_id, service.service_id, uid, uuid.UUID(found['id'])])
    session.execute('UPDATE take_parts_by_user SET listed_for = %s, listed_at = %s, service_id = %s '
                    'WHERE user_id = %s AND take_part_id = %s',
                    [gid, now, service.service_id, uid, take_part_id])


def unlist(group_id, made_at, take_part_id):
    session.execute('DELETE FROM group_ticks WHERE group_id = %s AND made_at = %s AND take_part_id = %s',
                    [group_id, made_at, take_part_id])


def ticks_page(group_id, before=None):
    """([{take_part_id, service_id, user_id, checklist_id, made_at}], next `before` or None), newest first."""
    params = [as_uuid(group_id)]
    where = 'group_id = %s'
    if before is not None:
        where += ' AND made_at < %s'
        params.append(before)
    rows = list(session.execute(
        f'SELECT made_at, take_part_id, service_id, user_id, checklist_id FROM group_ticks WHERE {where} '
        f'LIMIT {TICKS_PAGE + 1}', params))
    more = len(rows) > TICKS_PAGE
    rows = rows[:TICKS_PAGE]
    found = [{'take_part_id': r.take_part_id, 'service_id': r.service_id, 'user_id': r.user_id,
              'checklist_id': r.checklist_id, 'made_at': r.made_at} for r in rows]
    return found, (rows[-1].made_at if more else None)
