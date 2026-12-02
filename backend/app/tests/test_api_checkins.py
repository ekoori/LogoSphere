# Checking in, both ways (docs/plans/2026-12-02-volunteering-design.md, section 7): from two hours before a date's
# start to twelve hours after its end, the person says "I'm here" (if they said going or maybe) and an organiser
# marks who came, someone who never answered too. The roster shows whose marks. Conftest's people: Ada runs the
# sphere (so she organises its events), Ben is in it, Cy is outside.
from datetime import datetime, timedelta

from test_api_community import SOON, put_on


def soon_after(minutes):
    return (datetime.utcnow() + timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M')


def check_in(person, event, day, **more):
    return person.post(f'/api/events/{event}/checkin', {'day': day, **more})


def marks(seen):
    return {p['id']: (p['answer'], p['checkin']) for p in seen['people']}


def test_check_in_is_only_around_the_date(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    eid = put_on(ada, sphere)[1]['id']                          # nine days off
    ben.post(f'/api/events/{eid}/reply', {'day': SOON[:10], 'answer': 'going'})
    status, said = check_in(ben, eid, SOON[:10])
    assert status == 409 and 'two hours before' in said['message'], said
    assert check_in(ada, eid, SOON[:10], user=str(ben.id))[0] == 409
    seen = ben.get(f'/api/events/{eid}')[1]
    assert (seen['times'][0]['checkin_open'], seen['times'][0]['my_checkin']) == (False, None)


def test_both_check_in_and_the_roster_says_whose_mark(people):
    ada, ben, cy, sphere = people['ada'], people['ben'], people['cy'], people['sphere']
    starts = soon_after(60)
    day = starts[:10]
    status, made = put_on(ada, sphere, starts=starts, title='Check-in test planting')
    assert status == 201, made
    eid = made['id']
    assert made['times'][0]['checkin_open'] is True

    status, said = check_in(ben, eid, day)
    assert status == 403 and 'going or maybe' in said['message'], said
    ben.post(f'/api/events/{eid}/reply', {'day': day, 'answer': 'going'})
    status, seen = check_in(ben, eid, day)
    assert status == 200, seen
    assert marks(seen)[str(ben.id)] == ('going', 'self') and seen['my_checkin'] == 'self'
    assert ben.get(f'/api/events/{eid}')[1]['times'][0]['my_checkin'] == 'self'

    assert check_in(ben, eid, day, user=str(ada.id))[0] == 403          # only organisers mark others
    status, seen = check_in(ada, eid, day, user=str(ben.id), came=True)
    assert status == 200 and marks(seen)[str(ben.id)] == ('going', 'both'), seen
    status, seen = check_in(ada, eid, day, user=str(ada.id), came=True)  # she came without answering
    assert status == 200 and marks(seen)[str(ada.id)] == (None, 'organiser'), seen
    assert check_in(ada, eid, day, user=str(cy.id))[0] == 400           # outside the sphere: can't see it

    status, seen = check_in(ben, eid, day, here=False)                  # taking his own mark back
    assert status == 200 and marks(seen)[str(ben.id)] == ('going', 'organiser'), seen
    ben.post(f'/api/events/{eid}/reply', {'day': day, 'answer': None})
    status, seen = ben.get(f'/api/events/{eid}/roster?day={day}')       # checked in is taking part
    assert status == 200 and marks(seen)[str(ben.id)] == (None, 'organiser'), seen

    status, seen = ada.post(f'/api/events/{eid}/remove', {'day': day, 'user': str(ben.id)})
    assert status == 200 and str(ben.id) not in marks(seen), seen          # taken off: the marks go too
    assert ben.get(f'/api/events/{eid}/roster?day={day}')[0] == 403
