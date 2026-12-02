"""Reminders to those going (docs/plans/2026-12-02-volunteering-design.md, section 8).

Run every five minutes by logosphere-reminders.timer (`python -m app.jobs.reminders`). About a day and about two
hours before a date starts, everyone going hears of it: in their inbox, on their phones, and by email if they chose
"Event reminders". It reads event_going_by_day for the few local dates that could start within a day, not every
event. Each reminder goes once (reminders_sent, IF NOT EXISTS). One whose time passed while the job was down goes no
more, and one that was due before they said going isn't sent: they know.

`--backfill` fills event_going_by_day from the replies made before it existed (once, after the first deploy).
"""
import logging
import sys
from datetime import date, datetime, timedelta

from app.models.notification import Notification
from app.utils import demo, events
from app.utils.access import Sight

log = logging.getLogger('reminders')

DAY, SOON = 'day', 'soon'
# (kind, how long before the start it's due, until how long before the start it may still go)
WINDOWS = ((DAY, timedelta(hours=24), timedelta(hours=20)), (SOON, timedelta(hours=2), timedelta(0)))


def due(starts, now):
    """The kind of reminder due now for a date starting at `starts` (UTC), and when it fell due; else (None, None)."""
    for kind, lead, last in WINDOWS:
        if starts - lead <= now < starts - last:
            return kind, starts - lead
    return None, None


def message(kind, event, day):
    on = date.fromisoformat(day)
    at = f"{event.first:%H:%M} ({event.tz.replace('_', ' ')} time)"
    if kind == DAY:
        return f'In about a day: "{event.title}", {on:%a} {on.day} {on:%b} at {at}'
    return f'In about two hours: "{event.title}", at {at}'


def local_days(now):
    """The local dates whose times could start within the next day, in any zone."""
    today = now.date()
    return [(today + timedelta(days=n)).isoformat() for n in range(-1, 3)]


def run(now=None, only=None):
    """Send what is due; returns how many went. `only`: just these events (the tests, which mustn't remind anyone
    real at a made-up time)."""
    now = now or datetime.utcnow()
    sent, cache = 0, {}
    for day in local_days(now):
        for event_id, who in events.going_on(day):
            if only is not None and str(event_id) not in only:
                continue
            if event_id not in cache:
                cache[event_id] = events.get(event_id)
            event = cache[event_id]
            if not event or event.cancelled_at or day in event.skipped or not event.falls_on(day):
                continue
            kind, fell_due = due(event.time_on(day)[0], now)
            if not kind:
                continue
            answer, at = events.answered_at(event_id, day, who)
            if answer != events.GOING or (at and at > fell_due):
                continue
            if demo.is_agent(who) or not event.visible(Sight(who)):
                continue
            if not events.claim_reminder(event_id, day, who, kind):
                continue
            Notification.create(user_id=who, actor_id=None, actor_name='LogoSphere', type_='event_reminder',
                                message=message(kind, event, day), link=event.link)
            sent += 1
    return sent


def main(argv):
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    from app.utils import mailer, push
    try:
        if '--backfill' in argv:
            log.info('indexed %d going answers', events.index_going_backfill())
        else:
            count = run()
            if count:
                log.info('sent %d', count)
    finally:
        # Pushes and emails go from background threads: let them finish before the process ends.
        push._pool.shutdown(wait=True)
        mailer._pool.shutdown(wait=True)


if __name__ == '__main__':
    main(sys.argv[1:])
