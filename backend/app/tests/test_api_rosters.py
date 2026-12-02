# Events for volunteering (docs/plans/2026-12-02-volunteering-design.md, section 6): spots for each date, the roster
# of a date for its organisers and participants, taking someone off, and a Help opening linking an event. The people
# are conftest's: Ada and Ben share Ada's sphere; Cy is outside it.
from test_api_community import SOON, put_on
from test_api_sharing import post_opening


def reply(person, event, answer, day=SOON[:10]):
    return person.post(f"/api/events/{event}/reply", {'day': day, 'answer': answer})


def roster(person, event, day=SOON[:10]):
    return person.get(f"/api/events/{event}/roster?day={day}")


def test_spots_fill_and_then_its_maybe(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    status, made = put_on(ada, sphere, spots=1)
    assert status == 201, made
    eid = made['id']
    assert (made['spots'], made['times'][0]['spots_left']) == (1, 1)
    assert reply(ben, eid, 'going')[0] == 200
    status, said = reply(ada, eid, 'going')
    assert status == 409 and 'full' in said['message'], said
    assert reply(ada, eid, 'maybe')[0] == 200
    status, seen = reply(ben, eid, 'going')                     # saying it again isn't one more
    assert status == 200 and seen['times'][0]['spots_left'] == 0, seen

    for spots in (0, -1, 'two', True, 10_001):
        assert put_on(ada, sphere, spots=spots)[0] == 400, spots
    r = ada.client.patch(f'/api/events/{eid}', headers=ada.headers, json={'spots': None})
    assert r.status_code == 200 and r.get_json()['spots'] is None
    assert reply(ada, eid, 'going')[0] == 200                   # no limit now


def test_the_roster_is_for_organisers_and_that_dates_people(people):
    ada, ben, cy, sphere = people['ada'], people['ben'], people['cy'], people['sphere']
    eid = put_on(ada, sphere, spots=3)[1]['id']                 # Ada runs the sphere: she organises it
    assert roster(ben, eid)[0] == 403                           # not yet a participant, nor an organiser
    reply(ben, eid, 'no')
    assert roster(ben, eid)[0] == 403                           # can't isn't taking part
    reply(ben, eid, 'maybe')
    status, seen = roster(ben, eid)
    assert status == 200, seen
    assert ([p['answer'] for p in seen['people']], seen['spots_left'], seen['can_manage']) == (['maybe'], 3, False)
    assert roster(ada, eid)[1]['can_manage'] is True
    assert roster(cy, eid)[0] == 404                            # outside the sphere
    assert roster(ada, eid, day='2001-01-01')[0] == 400

    assert ben.post(f'/api/events/{eid}/remove', {'day': SOON[:10], 'user': str(ben.id)})[0] == 403
    status, after = ada.post(f'/api/events/{eid}/remove', {'day': SOON[:10], 'user': str(ben.id)})
    assert status == 200 and after['people'] == [], after
    assert ben.told('event_changed')[0]['message'].startswith('You were taken off')
    assert roster(ben, eid)[0] == 403
    assert ada.post(f'/api/events/{eid}/remove', {'day': SOON[:10], 'user': str(ben.id)})[0] == 404


def test_a_help_opening_links_an_event(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    eid = put_on(ada, sphere, spots=4, title='Roster test creek day')[1]['id']
    reply(ben, eid, 'going')
    oid = post_opening(ada, sphere, title='Roster test help at the creek', type='need', kind='help', event_id=eid)
    seen = ben.get(f'/api/openings/{oid}')[1]
    assert (seen['event_id'], seen['event']['title'], seen['event']['next']['spots_left']) == \
        (eid, 'Roster test creek day', 3)
    assert [o['id'] for o in ben.get(f'/api/events/{eid}')[1]['openings']] == [oid]

    status, said = ada.post('/api/openings', {'title': 'Roster test a thing', 'sphere_id': str(sphere),
                                              'kind': 'give', 'event_id': eid})
    assert status == 400, said                                  # only help links an event
    status, said = ben.post('/api/openings', {'title': 'Roster test not mine', 'sphere_id': str(sphere),
                                              'kind': 'help', 'event_id': eid})
    assert status == 400 and 'organise' in said['message'], said

    assert ada.patch(f'/api/openings/{oid}', {'kind': 'give'})[0] == 200     # no longer help: the link goes
    assert ben.get(f'/api/openings/{oid}')[1]['event'] is None
    assert ben.get(f'/api/events/{eid}')[1]['openings'] == []
    assert ada.patch(f'/api/openings/{oid}', {'kind': 'help', 'event_id': eid})[0] == 200
    assert [o['id'] for o in ben.get(f'/api/events/{eid}')[1]['openings']] == [oid]
    assert ada.patch(f'/api/openings/{oid}', {'event_id': None})[0] == 200
    assert ben.get(f'/api/events/{eid}')[1]['openings'] == []
