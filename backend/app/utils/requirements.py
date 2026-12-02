"""What an opening asks of whoever takes it up, and their ticks.

An opening may list a few short items ("18 or older", "Bring gloves"). Whoever takes it up ticks
each one; the ticks belong to that one taking-part (an acceptance, and the exchange Confirm makes
of it) and say what was agreed in the words of the moment. A tick is the person's own word, not a
check: LogoSphere verifies nothing. See docs/plans/2026-12-02-volunteering-design.md, section 3.
"""
import re
import uuid
from datetime import datetime

from app.db import session

MAX_ITEMS = 20
MAX_WORDS = 200

# The columns on services, opening_acceptances and meaning_trail are added by their models.
DDL = (
    # One row per ticked item: its words then, and (for an item linking a document) which version.
    'CREATE TABLE IF NOT EXISTS requirement_ticks ('
    'take_part_id uuid, item text, words text, document_id uuid, document_version int, '
    'user_id uuid, ticked_at timestamp, PRIMARY KEY ((take_part_id), item))',
    # Whose ticks are whose, for their data export and for deleting an account.
    'CREATE TABLE IF NOT EXISTS take_parts_by_user ('
    'user_id uuid, take_part_id uuid, service_id uuid, made_at timestamp, PRIMARY KEY ((user_id), take_part_id))',
    # Where it is listed for a group's managers (app/utils/checklists.py), so it can be moved or removed.
    'ALTER TABLE take_parts_by_user ADD IF NOT EXISTS listed_for uuid',
    'ALTER TABLE take_parts_by_user ADD IF NOT EXISTS listed_at timestamp',
)

OLD_APP = ("This opening asks you to tick a few things before you take it up. "
           "Update the app, or take it up on the website.")


def ensure_tables():
    for statement in DDL:
        session.execute(statement)


def _words(text):
    return re.sub(r'\s+', ' ', text).strip()


def clean(items):
    """The opening's own items as sent: (list, None) or (None, why not). Blank lines go, repeats go."""
    if items is None:
        return [], None
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        return None, 'Requirements are a list of short lines.'
    out = []
    for item in items:
        words = _words(item)
        if not words or words in out:
            continue
        if len(words) > MAX_WORDS:
            return None, f'Each requirement is at most {MAX_WORDS} characters.'
        out.append(words)
    if len(out) > MAX_ITEMS:
        return None, f'At most {MAX_ITEMS} requirements.'
    return out, None


def items_for(service):
    """Every item to tick for this opening: [{key, words}], in order: its own, then its group checklist's (whose
    keys differ, so an item in both keeps a tick of each). Clients tick by the words."""
    own = [{'key': w, 'words': w} for w in (getattr(service, 'requirements', None) or [])]
    if getattr(service, 'checklist_id', None):
        from app.utils import checklists
        own += checklists.items_to_tick(service.checklist_id)
    return own


def unticked(items, ticked):
    """The words of the items not among those ticked, each once."""
    return list(dict.fromkeys(i['words'] for i in items if i['words'] not in ticked))


def check_ticks(ticks):
    """The keys a client ticked, or None when it sent something else."""
    if not isinstance(ticks, list) or not all(isinstance(t, str) for t in ticks):
        return None
    return {_words(t) for t in ticks}


def new_take_part():
    return uuid.uuid4()


def record(take_part_id, user_id, service_id, items, ticked):
    """Store a tick for each item whose key was ticked; earlier ticks of the same item are kept as they were."""
    if not take_part_id:
        return
    now = datetime.utcnow()
    have = {t['item'] for t in ticks_of(take_part_id)}
    wrote = False
    for item in items:
        if item['words'] in ticked and item['key'] not in have:
            session.execute(
                'INSERT INTO requirement_ticks (take_part_id, item, words, document_id, document_version, user_id, ticked_at) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s)',
                [take_part_id, item['key'], item['words'], item.get('document_id'), item.get('document_version'),
                 uuid.UUID(str(user_id)), now])
            wrote = True
    if wrote:
        session.execute(
            'INSERT INTO take_parts_by_user (user_id, take_part_id, service_id, made_at) VALUES (%s, %s, %s, %s)',
            [uuid.UUID(str(user_id)), take_part_id, service_id, now])


def ticks_of(take_part_id):
    if not take_part_id:
        return []
    rows = session.execute(
        'SELECT item, words, document_id, document_version, user_id, ticked_at FROM requirement_ticks '
        'WHERE take_part_id = %s', [uuid.UUID(str(take_part_id))])
    return [{'item': r.item, 'words': r.words, 'ticked_at': r.ticked_at.isoformat() if r.ticked_at else None,
             'document_id': str(r.document_id) if r.document_id else None, 'document_version': r.document_version,
             'user_id': str(r.user_id) if r.user_id else None}
            for r in rows]


def missing(items, take_part_id):
    """The words of each item not yet ticked for this taking-part."""
    have = {t['item'] for t in ticks_of(take_part_id)} if items else set()
    return list(dict.fromkeys(i['words'] for i in items if i['key'] not in have))


def shown(take_part_id):
    """Ticks as a page shows them: what was ticked and when."""
    return [{'words': t['words'], 'ticked_at': t['ticked_at'], 'document_id': t['document_id'],
             'document_version': t['document_version']}
            for t in sorted(ticks_of(take_part_id), key=lambda t: t['ticked_at'] or '')]


def export(user_id):
    uid = uuid.UUID(str(user_id))
    out = []
    for r in session.execute('SELECT take_part_id, service_id FROM take_parts_by_user WHERE user_id = %s', [uid]):
        out.append({'opening': str(r.service_id) if r.service_id else None,
                    'ticked': [t for t in shown(r.take_part_id)]})
    return out


def forget(user_id):
    """An account deleted: its ticks go (an exchange's record then lacks them)."""
    from app.utils import checklists
    uid = uuid.UUID(str(user_id))
    for r in session.execute('SELECT take_part_id, listed_for, listed_at FROM take_parts_by_user WHERE user_id = %s',
                             [uid]):
        session.execute('DELETE FROM requirement_ticks WHERE take_part_id = %s', [r.take_part_id])
        if r.listed_for and r.listed_at:
            checklists.unlist(r.listed_for, r.listed_at, r.take_part_id)
    session.execute('DELETE FROM take_parts_by_user WHERE user_id = %s', [uid])
