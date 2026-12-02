"""Documents: an alliance's or project's own pages, such as a safety policy or how a working bee runs.

Written in the app, versioned on every save, read by whoever may see the group. The body is plain text in a small
set of formatting (# headings, - and 1. lists, **bold**, links, paragraphs) which the server parses into blocks, so
the site and the app draw the same thing without a markdown library and nothing unsafe gets through. See
docs/plans/2026-12-02-volunteering-design.md, section 4.
"""
import re
import uuid
from datetime import datetime

from app.db import session
from app.utils.access import as_uuid

TITLE_MAX, BODY_MAX = 120, 20_000
PER_GROUP = 100             # documents a group keeps, removed ones aside
VERSIONS_SHOWN = 50
KINDS = ('alliance', 'project')

DDL = (
    'CREATE TABLE IF NOT EXISTS group_documents ('
    'group_id uuid, document_id uuid, title text, version int, updated_at timestamp, updated_by uuid, '
    'removed_at timestamp, PRIMARY KEY ((group_id), document_id))',
    'CREATE TABLE IF NOT EXISTS document_versions ('
    'document_id uuid, version int, group_id uuid, title text, body text, made_at timestamp, made_by uuid, '
    'PRIMARY KEY ((document_id), version)) WITH CLUSTERING ORDER BY (version DESC)',
)


def ensure_tables():
    for statement in DDL:
        session.execute(statement)


# -- the words ---------------------------------------------------------------
HEADING = re.compile(r'^(#{1,3})\s+(.+)$')
BULLET = re.compile(r'^[-*]\s+(.+)$')
NUMBERED = re.compile(r'^\d{1,3}[.)]\s+(.+)$')
LINK = re.compile(r'\[([^\]\n]{1,200})\]\(((?:https?://|mailto:)[^\s)]{1,500})\)|(https?://[^\s<>()\[\]]{1,500})')
BOLD = re.compile(r'\*\*(.+?)\*\*')


def _bold(text):
    out, at = [], 0
    for m in BOLD.finditer(text):
        if m.start() > at:
            out.append({'text': text[at:m.start()]})
        out.append({'text': m.group(1), 'bold': True})
        at = m.end()
    if at < len(text):
        out.append({'text': text[at:]})
    return out


def spans(text):
    """A line's runs: plain, bold, or a link (http, https or mailto only)."""
    out, at = [], 0
    for m in LINK.finditer(text):
        if m.group(3):                                  # a bare address: its last stop or comma is the sentence's
            url = m.group(3).rstrip('.,;:!?')
            start, end = m.start(3), m.start(3) + len(url)
            words = url
        else:
            url, start, end, words = m.group(2), m.start(), m.end(), m.group(1)
        out += _bold(text[at:start])
        out.append({'text': words, 'link': url})
        at = end
    out += _bold(text[at:])
    return [s for s in out if s['text']]


def blocks(body):
    """Headings, paragraphs and lists, in order. Lines next to each other make one paragraph."""
    out, para, items = [], [], None

    def end_paragraph():
        if para:
            out.append({'type': 'paragraph', 'spans': spans(' '.join(para))})
            para.clear()

    def end_list():
        nonlocal items
        if items:
            out.append(items)
        items = None

    for raw in (body or '').splitlines():
        line = raw.strip()
        if not line:
            end_paragraph()
            end_list()
            continue
        heading = HEADING.match(line)
        if heading:
            end_paragraph()
            end_list()
            out.append({'type': 'heading', 'level': len(heading.group(1)), 'spans': spans(heading.group(2))})
            continue
        bullet, numbered = BULLET.match(line), NUMBERED.match(line)
        if bullet or numbered:
            end_paragraph()
            ordered = not bullet
            if items is None or items['ordered'] != ordered:
                end_list()
                items = {'type': 'list', 'ordered': ordered, 'items': []}
            items['items'].append(spans((bullet or numbered).group(1)))
            continue
        end_list()
        para.append(line)
    end_paragraph()
    end_list()
    return out


def clean(data, was=None):
    """({title, body}, None) or (None, what's wrong). `was`: the document being edited."""
    title = data.get('title', was['title'] if was else None)
    body = data.get('body', was['body'] if was else None)
    if not isinstance(title, str) or not isinstance(body, str):
        return None, 'A document has a title and words.'
    title = ' '.join(title.split())
    body = body.replace('\r\n', '\n').strip()
    if not title:
        return None, 'Give it a title.'
    if len(title) > TITLE_MAX:
        return None, f'Keep the title under {TITLE_MAX} characters.'
    if not body:
        return None, 'Write something in it.'
    if len(body) > BODY_MAX:
        return None, f'Keep it under {BODY_MAX:,} characters.'
    return {'title': title, 'body': body}, None


# -- storage -----------------------------------------------------------------
def of_group(group_id, with_removed=False):
    rows = session.execute(
        'SELECT document_id, title, version, updated_at, removed_at FROM group_documents WHERE group_id = %s',
        [as_uuid(group_id)])
    found = [{'id': str(r.document_id), 'title': r.title, 'version': r.version,
              'updated_at': r.updated_at.isoformat() if r.updated_at else None}
             for r in rows if with_removed or not r.removed_at]
    return sorted(found, key=lambda d: (d['title'] or '').lower())


def count(group_id):
    return len(of_group(group_id))


def create(group_id, fields, user_id):
    doc_id, now = uuid.uuid4(), datetime.utcnow()
    _write_version(doc_id, 1, group_id, fields, user_id, now)
    return get(doc_id)


def save(document, fields, user_id):
    """A new version, unless nothing changed."""
    if fields['title'] == document['title'] and fields['body'] == document['body']:
        return document
    _write_version(uuid.UUID(document['id']), document['version'] + 1, uuid.UUID(document['group_id']), fields,
                   user_id, datetime.utcnow())
    return get(document['id'])


def _write_version(doc_id, version, group_id, fields, user_id, now):
    session.execute(
        'INSERT INTO document_versions (document_id, version, group_id, title, body, made_at, made_by) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s)',
        [doc_id, version, group_id, fields['title'], fields['body'], now, as_uuid(user_id)])
    session.execute(
        'INSERT INTO group_documents (group_id, document_id, title, version, updated_at, updated_by) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        [group_id, doc_id, fields['title'], version, now, as_uuid(user_id)])


def get(document_id, version=None):
    """The document as it is (or as one version was), or None. Removed ones say when."""
    doc_id = as_uuid(document_id)
    if not doc_id:
        return None
    cols = 'version, group_id, title, body, made_at, made_by'
    if version is None:
        row = session.execute(f'SELECT {cols} FROM document_versions WHERE document_id = %s LIMIT 1', [doc_id]).one()
    else:
        row = session.execute(f'SELECT {cols} FROM document_versions WHERE document_id = %s AND version = %s',
                              [doc_id, version]).one()
    if not row:
        return None
    listed = session.execute('SELECT version, removed_at FROM group_documents WHERE group_id = %s AND document_id = %s',
                             [row.group_id, doc_id]).one()
    return {'id': str(doc_id), 'group_id': str(row.group_id), 'title': row.title, 'body': row.body,
            'version': row.version, 'latest_version': listed.version if listed else row.version,
            'made_at': row.made_at.isoformat() if row.made_at else None,
            'made_by': str(row.made_by) if row.made_by else None,
            'removed': bool(listed and listed.removed_at)}


def versions(document_id):
    rows = session.execute(f'SELECT version, made_at, made_by FROM document_versions WHERE document_id = %s '
                           f'LIMIT {VERSIONS_SHOWN}', [as_uuid(document_id)])
    return [{'version': r.version, 'made_at': r.made_at.isoformat() if r.made_at else None,
             'made_by': str(r.made_by) if r.made_by else None} for r in rows]


def remove(document):
    session.execute('UPDATE group_documents SET removed_at = %s WHERE group_id = %s AND document_id = %s',
                    [datetime.utcnow(), uuid.UUID(document['group_id']), uuid.UUID(document['id'])])


def titles(document_ids):
    """[{id, title, version}] of those still there, in the order given."""
    out = []
    for doc_id in document_ids or ():
        doc = get(doc_id)
        if doc and not doc['removed']:
            out.append({'id': doc['id'], 'title': doc['title'], 'version': doc['version'], 'group_id': doc['group_id']})
    return out
