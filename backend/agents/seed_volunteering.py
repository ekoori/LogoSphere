"""Once: a demo project shows the volunteering features (docs/plans/2026-12-02-volunteering-design.md, "The personas").

Riverside Commons' Community Tool Library, run by a persona, gets a shift guide (a document), a checklist that links
it, a weekly desk event with spots, and a Help opening that uses all three, so each can be tried in a demo sphere.
It acts through the API as the persona who runs the project, like the director. Run again, it finds what it made and
adds only what's missing.

    cd /srv/logosphere/backend && set -a && . ./prod.env && . ./agents.env && set +a
    .venv/bin/python -m agents.seed_volunteering
"""
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from agents import store
from agents.personas import load as load_personas
from agents.platform import Platform

log = logging.getLogger('seed')

SPHERE, PROJECT, ORGANISER = 'Riverside Commons', 'Community Tool Library', 'Steve Wozniac'
TZ = 'Australia/Sydney'

GUIDE_TITLE = 'Tool library desk: the shift guide'
GUIDE = """# Before you open
- Unlock the shed and put the A-frame sign out on the footpath.
- Check the returns shelf: anything back since last week gets a quick look and a wipe.

# Lending a tool
1. Find the borrower in the lending book, or add them with a name and a phone number.
2. Write down the tool, today's date and when it's due back (two weeks, unless they ask for longer).
3. Show anyone new how to use it safely. For the mower, the hedge trimmer and the drill, ask them to try it once in front of you.

# When something comes back
- Tick it off in the book and check that it works.
- Broken or worn? Put it on the **repair shelf** with a note, not back on the rack.

# Safety
- Closed-toe shoes behind the desk, always.
- Nobody under 18 borrows the power tools.
- The first aid kit hangs by the door. Tell the coordinator about anything that needed it.

# Closing up
- Bring the sign in, lock the shed and leave the key in the lock box.
"""

CHECKLIST_TITLE = 'Before your first desk shift'
EVENT_TITLE = 'Tool library desk'
EVENT_ABOUT = ('Three volunteers a Saturday run the lending desk at the shed. Say going for the dates you can do, '
               'and check in when you arrive.')
OPENING_TITLE = 'Volunteers for the Saturday tool library desk'
OPENING_ABOUT = ('Lend tools, log returns and show newcomers how to use them safely. Pick the Saturdays that suit you '
                 'on the event; one shift a month is plenty.')


def next_saturday(now=None):
    """The coming Saturday at ten, on the sphere's clock, as the event form sends it."""
    here = (now or datetime.now(ZoneInfo(TZ))).date()
    day = here + timedelta(days=(5 - here.weekday()) % 7 or 7)
    return f'{day.isoformat()}T10:00'


def main():
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    organiser = next(p for p in load_personas() if p.name == ORGANISER)
    api = Platform(store.token_for(organiser.user_id, organiser.email))
    project = next(r for r in store.db.execute('SELECT project_id, name, sphere_id FROM projects') if r.name == PROJECT)
    pid, sid = str(project.project_id), str(project.sphere_id)

    docs = api.get(f'/api/groups/{pid}/documents').get('documents') or []
    guide = next((d for d in docs if d['title'] == GUIDE_TITLE), None) or api.post(
        f'/api/groups/{pid}/documents', {'title': GUIDE_TITLE, 'body': GUIDE})['document']
    log.info('document %s', guide['id'])

    lists = api.get(f'/api/groups/{pid}/checklists').get('checklists') or []
    checklist = next((c for c in lists if c['title'] == CHECKLIST_TITLE), None) or api.post(
        f'/api/groups/{pid}/checklists', {'title': CHECKLIST_TITLE, 'items': [
            {'words': "I've read the shift guide", 'document_id': guide['id']},
            {'words': "I'm 18 or older"},
            {'words': 'I can lift about 10 kg'},
        ]})['checklist']
    log.info('checklist %s', checklist['id'])

    events = api.get(f'/api/events?group={pid}').get('events') or []
    event = next((e for e in events if e['title'] == EVENT_TITLE), None) or api.post('/api/events', {
        'title': EVENT_TITLE, 'description': EVENT_ABOUT, 'starts': next_saturday(), 'tz': TZ, 'length_min': 180,
        'repeats': 'weekly', 'spots': 3, 'host_id': pid})
    log.info('event %s', event['id'])

    openings = api.get('/api/openings')
    mine = next((o for o in openings if o.get('title') == OPENING_TITLE and o.get('sphere_id') == sid), None)
    if not mine:
        mine = api.post('/api/openings', {
            'type': 'need', 'cadence': 'perpetual', 'kind': 'help', 'time_commitment': 'About 3 h, a Saturday a month',
            'title': OPENING_TITLE, 'description': OPENING_ABOUT, 'sphere_id': sid, 'sphere_name': SPHERE,
            'project_name': PROJECT, 'requirements': ['Closed-toe shoes'], 'checklist_id': checklist['id'],
            'document_ids': [guide['id']], 'event_id': event['id']})
    log.info('opening %s', mine.get('service_id'))


if __name__ == '__main__':
    main()
