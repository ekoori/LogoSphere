# Reminders to those going (docs/plans/2026-12-02-volunteering-design.md, section 8): about a day and about two hours
# before a date, once each, only to those going, and not when they said going after it was due. `run` is limited to
# the test's own events: a made-up clock must never remind anyone real.
from datetime import datetime, timedelta

from test_api_community import SOON, put_on

from app.jobs import reminders


def say(person, event, answer, day):
    return person.post(f'/api/events/{event}/reply', {'day': day, 'answer': answer})


def reminded(person):
    return [n['message'] for n in person.told('event_reminder')]


def test_the_due_windows():
    starts = datetime(2027, 3, 6, 19, 0)
    assert reminders.due(starts, starts - timedelta(hours=23))[0] == 'day'
    assert reminders.due(starts, starts - timedelta(hours=19))[0] is None        # too late for that one
    assert reminders.due(starts, starts - timedelta(minutes=90))[0] == 'soon'
    assert reminders.due(starts, starts)[0] is None
    assert reminders.due(starts, starts - timedelta(days=3))[0] is None


def test_those_going_are_reminded_once_a_day_and_two_hours_before(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    eid = put_on(ada, sphere, title='Reminder test working bee')[1]['id']
    day = SOON[:10]
    starts = datetime.strptime(SOON, '%Y-%m-%dT%H:%M')          # UTC
    say(ben, eid, 'going', day)
    say(ada, eid, 'maybe', day)

    assert reminders.run(starts - timedelta(hours=23), only={eid}) == 1
    assert reminders.run(starts - timedelta(hours=22), only={eid}) == 0           # once
    assert reminded(ben)[0].startswith('In about a day: "Reminder test working bee"')
    assert reminded(ada) == []                                                    # maybe isn't going

    say(ben, eid, None, day)
    assert reminders.run(starts - timedelta(hours=1), only={eid}) == 0            # no longer going
    say(ben, eid, 'going', day)
    assert reminders.run(starts - timedelta(hours=1), only={eid}) == 1
    assert reminded(ben)[0].startswith('In about two hours: "Reminder test working bee", at 19:00 (UTC time)')


def test_no_reminder_for_going_said_after_it_was_due(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    starts = (datetime.utcnow() + timedelta(minutes=70)).replace(second=0, microsecond=0)
    eid = put_on(ada, sphere, starts=starts.strftime('%Y-%m-%dT%H:%M'), title='Reminder test late')[1]['id']
    say(ben, eid, 'going', starts.date().isoformat())
    assert reminders.run(only={eid}) == 0                                         # he knows: he just said it
    assert reminded(ben) == []
