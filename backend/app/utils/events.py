"""Events: what's on, where, and who's coming.

An event is a group's (any of its members may put one on) or, with no group,
for everyone signed in. It is seen by whoever may look inside its sphere, like
an opening. Attendance is for one date, since events repeat.
"""
import uuid
from datetime import date, datetime, timedelta

from app.db import session
from app.utils import ai_pictures, groups, image_store, recurrence
from app.utils.access import as_uuid
from app.utils.permissions import can_manage_entity, is_platform_admin

DDL = (
    'CREATE TABLE IF NOT EXISTS events ('
    'event_id uuid PRIMARY KEY, title text, description text, host_id uuid, host_kind text, sphere_id uuid, '
    'creator_id uuid, starts_local text, tz text, length_min int, repeats text, until_day text, skipped set<text>, '
    'place text, image blob, image_object text, has_image boolean, cancelled_at timestamp, made_at timestamp)',
    'CREATE TABLE IF NOT EXISTS event_replies ('
    'event_id uuid, on_day text, user_id uuid, answer text, answered_at timestamp, '
    'PRIMARY KEY ((event_id), on_day, user_id))',
    # How many people each date needs; null, no limit (docs/plans/2026-12-02-volunteering-design.md, section 6).
    'ALTER TABLE events ADD IF NOT EXISTS spots int',
    # Help openings that link the event (services.event_id), so its page can name them.
    'CREATE TABLE IF NOT EXISTS event_openings ('
    'event_id uuid, service_id uuid, linked_at timestamp, PRIMARY KEY ((event_id), service_id))',
    # Who came to a date, marked both ways: by themselves and by an organiser (section 7).
    'CREATE TABLE IF NOT EXISTS event_checkins ('
    'event_id uuid, on_day text, user_id uuid, self_at timestamp, organiser_at timestamp, organiser_id uuid, '
    'PRIMARY KEY ((event_id), on_day, user_id))',
    # Who is going, by date: what the reminders job reads instead of every event (section 8).
    'CREATE TABLE IF NOT EXISTS event_going_by_day ('
    'on_day text, event_id uuid, user_id uuid, PRIMARY KEY ((on_day), event_id, user_id))',
    # Each reminder once: written IF NOT EXISTS before it goes.
    'CREATE TABLE IF NOT EXISTS reminders_sent ('
    'event_id uuid, on_day text, user_id uuid, kind text, sent_at timestamp, '
    'PRIMARY KEY ((event_id, on_day), user_id, kind))',
)
COLS = ('event_id, title, description, host_id, host_kind, sphere_id, creator_id, starts_local, tz, length_min, '
        'repeats, until_day, skipped, place, image_object, has_image, cancelled_at, made_at, spots')
LOCAL = '%Y-%m-%dT%H:%M'
GOING, MAYBE, CANT = 'going', 'maybe', 'no'
ANSWERS = (GOING, MAYBE, CANT)
EDITABLE = ('title', 'description', 'starts_local', 'tz', 'length_min', 'repeats', 'until_day', 'spots')
SPOTS_MOST = 10_000
# Checking in opens two hours before a date starts and closes twelve hours after it ends.
CHECKIN_BEFORE, CHECKIN_AFTER = timedelta(hours=2), timedelta(hours=12)
BOTH, SELF, ORGANISER = 'both', 'self', 'organiser'


def ensure_tables():
    for statement in DDL:
        session.execute(statement)


class Event:
    def __init__(self, row):
        for name in (c.strip() for c in COLS.split(',')):
            setattr(self, name, getattr(row, name, None))
        self.skipped = set(self.skipped or ())
        self.repeats = self.repeats or recurrence.NEVER
        self.length_min = self.length_min or 60
        self.first = datetime.strptime(self.starts_local, LOCAL) if self.starts_local else datetime.min
        self.until = date.fromisoformat(self.until_day) if self.until_day else None

    @property
    def link(self):
        return f'/event?id={self.event_id}'

    # -- when --------------------------------------------------------------
    def upcoming(self, now):
        if self.cancelled_at:
            return None
        return recurrence.upcoming(self.first, self.tz, self.repeats, self.until, self.length_min, now, self.skipped)

    def times(self, now, count):
        """The next few, skipped ones marked; the first, for one that's over."""
        found = recurrence.times(self.first, self.tz, self.repeats, self.until, self.length_min, now, count, self.skipped)
        return found or recurrence.times(self.first, self.tz, self.repeats, self.until, self.length_min, None, 1, self.skipped)

    def falls_on(self, day):
        return recurrence.falls_on(self.first, self.repeats, self.until, day)

    def time_on(self, day):
        """(starts, ends), UTC, of the date `day` (ISO), which must be one of its dates."""
        starts = recurrence.to_utc(datetime.combine(date.fromisoformat(day), self.first.time()), self.tz)
        return starts, starts + timedelta(minutes=self.length_min)

    def checkin_open(self, day, now=None):
        """Whether that date takes check-ins now: it's on, and within its window."""
        if self.cancelled_at or day in self.skipped:
            return False
        starts, ends = self.time_on(day)
        now = now or datetime.utcnow()
        return starts - CHECKIN_BEFORE <= now <= ends + CHECKIN_AFTER

    # -- who ---------------------------------------------------------------
    def visible(self, sight):
        # Having made it is no pass: whoever left the sphere is outside it.
        return sight.sphere(self.sphere_id)

    def managed(self, user_id):
        me = as_uuid(user_id)
        if not me:
            return False
        if is_platform_admin(me):
            return True
        if not self.host_id:
            return me == self.creator_id
        if can_manage_entity(self.host_id, me):
            return True
        host = self.host() if me == self.creator_id else None
        return bool(host) and me in host.members        # whoever made it, while they're in the group

    def host(self):
        return groups.find(self.host_id) if self.host_id else None


def get(event_id):
    eid = as_uuid(event_id)
    row = session.execute(f'SELECT {COLS} FROM events WHERE event_id = %s', [eid]).one() if eid else None
    return Event(row) if row and row.starts_local else None


def everything():
    return [Event(row) for row in session.execute(f'SELECT {COLS} FROM events') if row.starts_local]


def create(fields, host, creator):
    eid = uuid.uuid4()
    session.execute(
        'INSERT INTO events (event_id, title, description, host_id, host_kind, sphere_id, creator_id, starts_local, tz, '
        'length_min, repeats, until_day, made_at, spots) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
        [eid, fields['title'], fields['description'], host.id if host else None, host.kind if host else None,
         host.sphere_id if host else None, as_uuid(creator), fields['starts_local'], fields['tz'], fields['length_min'],
         fields['repeats'], fields['until_day'], datetime.utcnow(), fields.get('spots')])
    return get(eid)


def update(event, changed):
    names = [name for name in EDITABLE if name in changed]
    if names:
        session.execute(f"UPDATE events SET {', '.join(f'{n} = %s' for n in names)} WHERE event_id = %s",
                        [changed[n] for n in names] + [event.event_id])
    return get(event.event_id)


def cancel(event, day=None):
    if day:
        session.execute('UPDATE events SET skipped = skipped + %s WHERE event_id = %s', [{day}, event.event_id])
    else:
        session.execute('UPDATE events SET cancelled_at = %s WHERE event_id = %s', [datetime.utcnow(), event.event_id])


def put_back(event, day):
    session.execute('UPDATE events SET skipped = skipped - %s WHERE event_id = %s', [{day}, event.event_id])


def of_group(group_id):
    gid = as_uuid(group_id)
    return [e for e in everything() if gid in (e.host_id, e.sphere_id)]


def delete(event):
    for day in replies(event.event_id):
        session.execute('DELETE FROM event_going_by_day WHERE on_day = %s AND event_id = %s', [day, event.event_id])
        session.execute('DELETE FROM reminders_sent WHERE event_id = %s AND on_day = %s', [event.event_id, day])
    for table in ('event_replies', 'event_openings', 'event_checkins', 'events'):
        session.execute(f'DELETE FROM {table} WHERE event_id = %s', [event.event_id])


def set_image(event, data):
    key, blob = image_store.store(data, 'banner')
    ai_pictures.note_upload(data, key)
    session.execute('UPDATE events SET image = %s, image_object = %s, has_image = true WHERE event_id = %s',
                    [blob, key, event.event_id])


def image(event):
    row = session.execute('SELECT image, image_object FROM events WHERE event_id = %s', [event.event_id]).one()
    return image_store.fetch(row.image_object, row.image) if row else None


# -- Attendance --------------------------------------------------------------
def replies(event_id):
    """{day: {who: answer}}"""
    out = {}
    for row in session.execute('SELECT on_day, user_id, answer FROM event_replies WHERE event_id = %s', [event_id]):
        if row.answer:
            out.setdefault(row.on_day, {})[row.user_id] = row.answer
    return out


def reply(event, day, user_id, answer):
    key = [event.event_id, day, as_uuid(user_id)]
    if answer is None:
        session.execute('DELETE FROM event_replies WHERE event_id = %s AND on_day = %s AND user_id = %s', key)
    else:
        session.execute('INSERT INTO event_replies (event_id, on_day, user_id, answer, answered_at) '
                        'VALUES (%s, %s, %s, %s, %s)', key + [answer, datetime.utcnow()])
    _index_going(event.event_id, day, user_id, answer == GOING)


def _index_going(event_id, day, user_id, going):
    key = [day, as_uuid(event_id), as_uuid(user_id)]
    if going:
        session.execute('INSERT INTO event_going_by_day (on_day, event_id, user_id) VALUES (%s, %s, %s)', key)
    else:
        session.execute('DELETE FROM event_going_by_day WHERE on_day = %s AND event_id = %s AND user_id = %s', key)


def going_on(day):
    """[(event_id, user_id)] going on that local date, any event."""
    return [(r.event_id, r.user_id) for r in session.execute(
        'SELECT event_id, user_id FROM event_going_by_day WHERE on_day = %s', [day])]


def answered_at(event_id, day, user_id):
    """(answer, answered_at) of one person on one date, or (None, None)."""
    row = session.execute('SELECT answer, answered_at FROM event_replies WHERE event_id = %s AND on_day = %s '
                          'AND user_id = %s', [as_uuid(event_id), day, as_uuid(user_id)]).one()
    return (row.answer, row.answered_at) if row else (None, None)


def claim_reminder(event_id, day, user_id, kind):
    """True the once a reminder may go; written before it is sent, so a crash loses one rather than doubling it."""
    return bool(session.execute(
        'INSERT INTO reminders_sent (event_id, on_day, user_id, kind, sent_at) VALUES (%s, %s, %s, %s, %s) IF NOT EXISTS',
        [as_uuid(event_id), day, as_uuid(user_id), kind, datetime.utcnow()]).was_applied)


def index_going_backfill():
    """Once, for replies from before the index: every going answer into event_going_by_day. Returns how many."""
    count = 0
    for r in session.execute('SELECT event_id, on_day, user_id, answer FROM event_replies'):
        if r.answer == GOING:
            _index_going(r.event_id, r.on_day, r.user_id, True)
            count += 1
    return count


def answers_on(event_id, day):
    """[(who, answer, answered_at)] for one date."""
    return [(r.user_id, r.answer, r.answered_at) for r in session.execute(
        'SELECT user_id, answer, answered_at FROM event_replies WHERE event_id = %s AND on_day = %s', [event_id, day])
        if r.answer]


def answer_of(event_id, day, user_id):
    row = session.execute('SELECT answer FROM event_replies WHERE event_id = %s AND on_day = %s AND user_id = %s',
                          [event_id, day, as_uuid(user_id)]).one()
    return row.answer if row else None


# -- Check-ins ------------------------------------------------------------------
def mark_of(row):
    """'both', 'self', 'organiser', or None: whose marks say they came."""
    if not row or not (row.self_at or row.organiser_at):
        return None
    return BOTH if row.self_at and row.organiser_at else SELF if row.self_at else ORGANISER


def checkins(event_id, day=None):
    """{day: {who: row}}, or {who: row} for one date; a row has self_at, organiser_at, organiser_id."""
    if day is not None:
        return {r.user_id: r for r in session.execute(
            'SELECT user_id, self_at, organiser_at, organiser_id FROM event_checkins WHERE event_id = %s AND on_day = %s',
            [as_uuid(event_id), day]) if mark_of(r)}
    out = {}
    for r in session.execute('SELECT on_day, user_id, self_at, organiser_at, organiser_id FROM event_checkins '
                             'WHERE event_id = %s', [as_uuid(event_id)]):
        if mark_of(r):
            out.setdefault(r.on_day, {})[r.user_id] = r
    return out


def checkin_of(event_id, day, user_id):
    return session.execute('SELECT user_id, self_at, organiser_at, organiser_id FROM event_checkins '
                           'WHERE event_id = %s AND on_day = %s AND user_id = %s',
                           [as_uuid(event_id), day, as_uuid(user_id)]).one()


def _keep_checkin(event_id, day, user_id, self_at, organiser_at, organiser_id):
    key = [as_uuid(event_id), day, as_uuid(user_id)]
    if not self_at and not organiser_at:
        session.execute('DELETE FROM event_checkins WHERE event_id = %s AND on_day = %s AND user_id = %s', key)
    else:
        session.execute('INSERT INTO event_checkins (event_id, on_day, user_id, self_at, organiser_at, organiser_id) '
                        'VALUES (%s, %s, %s, %s, %s, %s)', key + [self_at, organiser_at, organiser_id])


def check_in(event_id, day, user_id, here=True):
    """Their own mark: "I'm here", or taking it back."""
    was = checkin_of(event_id, day, user_id)
    _keep_checkin(event_id, day, user_id, (was and was.self_at or datetime.utcnow()) if here else None,
                  was.organiser_at if was else None, was.organiser_id if was else None)


def mark_came(event_id, day, user_id, organiser_id, came=True):
    """An organiser's mark: they came (a walk-in too), or taking it back."""
    was = checkin_of(event_id, day, user_id)
    if came:
        at, by = (was.organiser_at, was.organiser_id) if was and was.organiser_at else (datetime.utcnow(), as_uuid(organiser_id))
    else:
        at = by = None
    _keep_checkin(event_id, day, user_id, was.self_at if was else None, at, by)


def clear_checkin(event_id, day, user_id):
    session.execute('DELETE FROM event_checkins WHERE event_id = %s AND on_day = %s AND user_id = %s',
                    [as_uuid(event_id), day, as_uuid(user_id)])


# -- Openings that link it ------------------------------------------------------
def link_opening(event_id, service_id):
    session.execute('INSERT INTO event_openings (event_id, service_id, linked_at) VALUES (%s, %s, %s)',
                    [as_uuid(event_id), as_uuid(service_id), datetime.utcnow()])


def unlink_opening(event_id, service_id):
    session.execute('DELETE FROM event_openings WHERE event_id = %s AND service_id = %s',
                    [as_uuid(event_id), as_uuid(service_id)])


def linked_openings(event_id):
    return [r.service_id for r in session.execute('SELECT service_id FROM event_openings WHERE event_id = %s',
                                                  [as_uuid(event_id)])]


def expecting(event, day=None, now=None):
    """Whom a change matters to: going or maybe, on that date or any still to come."""
    today = (now or datetime.utcnow()).date().isoformat()
    out = set()
    for on, answers in replies(event.event_id).items():
        # A day's slack: the event's date can be behind UTC's.
        if (day and on != day) or (not day and on < today and event.repeats != recurrence.NEVER):
            continue
        out |= {who for who, answer in answers.items() if answer in (GOING, MAYBE)}
    return out


# -- Accounts -----------------------------------------------------------------
def export(user_id):
    me = as_uuid(user_id)
    made = [{'id': str(e.event_id), 'title': e.title, 'starts': e.starts_local, 'time_zone': e.tz}
            for e in everything() if e.creator_id == me]
    answered = [{'id': str(r.event_id), 'date': r.on_day, 'answer': r.answer}
                for r in session.execute('SELECT event_id, on_day, user_id, answer FROM event_replies') if r.user_id == me]
    came = [{'id': str(r.event_id), 'date': r.on_day, 'i_said': bool(r.self_at),
             'organiser_said': bool(r.organiser_at)}
            for r in session.execute('SELECT event_id, on_day, user_id, self_at, organiser_at FROM event_checkins')
            if r.user_id == me and mark_of(r)]
    return {'made': made, 'replies': answered, 'check_ins': came}


def forget(user_id):
    """Their replies and check-ins go. Their events with no group are cancelled, keeping only
    name and time (the place may be their home); a group's stay its own."""
    from app.models.notification import Notification        # models import utils
    me, now = as_uuid(user_id), datetime.utcnow()
    for table in ('event_replies', 'event_checkins'):
        for row in session.execute(f'SELECT event_id, on_day, user_id FROM {table}'):
            if row.user_id == me:
                session.execute(f'DELETE FROM {table} WHERE event_id = %s AND on_day = %s AND user_id = %s',
                                [row.event_id, row.on_day, me])
                if table == 'event_replies':
                    _index_going(row.event_id, row.on_day, me, False)
                    session.execute('DELETE FROM reminders_sent WHERE event_id = %s AND on_day = %s AND user_id = %s',
                                    [row.event_id, row.on_day, me])
    for event in everything():
        if event.creator_id != me or event.host_id:
            continue
        waiting = expecting(event) - {me} if event.upcoming(now) else ()
        session.execute("UPDATE events SET cancelled_at = %s, description = %s, place = null, image = null, "
                        "image_object = null, has_image = false WHERE event_id = %s",
                        [event.cancelled_at or now, '', event.event_id])
        for person in waiting:
            Notification.create(user_id=person, actor_id=None, actor_name='LogoSphere', type_='event_changed',
                                message=f'Cancelled: "{event.title}"', link=event.link)
