"""The director end to end against an in-memory store and a fake platform."""
import types
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from agents import config
from agents.personas import Persona

NOW = datetime(2026, 11, 20, 10, 0)
SPHERE = 'sph-1'
MARIE, JOE, REAL = 'p-marie', 'p-joe', 'real-1'


class FakeStore(types.ModuleType):
    """Just enough of agents.store, in memory."""

    def __init__(self):
        super().__init__('fake_store')
        self.settings, self.queue, self.done, self.log = {}, [], set(), []
        self.db = SimpleNamespace(execute=lambda q, *a: [SimpleNamespace(key=k) for k in self.done])

    def paused(self, now=None): return False
    def setting(self, k, d=None): return self.settings.get(k, d)
    def set_setting(self, k, v): self.settings[k] = v
    def json_setting(self, k, d=None): return self.settings.get(k, d)
    def set_json_setting(self, k, v): self.settings[k] = v
    def mark_done(self, k): self.done.add(k)
    def token_for(self, uid, email): return f'token-{uid}'
    def usage_today(self): return {'claude_calls': 0, 'images': 0, 'actions': 0, 'claude_in': 0, 'claude_out': 0}

    def enqueue(self, due_at, persona_id, action, payload, origin='real', sphere_id=None):
        self.queue.append({'due_at': due_at, 'task_id': len(self.queue), 'persona_id': persona_id,
                           'action': action, 'payload': payload, 'origin': origin, 'sphere_id': sphere_id})

    def due(self, now=None, limit=10):
        return [t for t in self.queue if t['due_at'] <= now][:limit]

    def remove(self, task): self.queue.remove(task)
    def postpone(self, task, minutes): task['due_at'] += timedelta(minutes=minutes)

    def log_action(self, persona_id, action, detail, **kw):
        self.log.append((persona_id, action, detail, kw))


class FakeApi:
    def __init__(self, routes, calls, who):
        self.routes, self.calls, self.who = routes, calls, who

    def get(self, path):
        self.calls.append((self.who, 'GET', path, None))
        value = self.routes.get(('GET', path))
        return value(self.who) if callable(value) else value

    def post(self, path, body=None):
        self.calls.append((self.who, 'POST', path, body))
        value = self.routes.get(('POST', path), {})
        return value(self.who) if callable(value) else value

    def upload(self, path, field, data, **kw):
        self.calls.append((self.who, 'UPLOAD', path, len(data)))
        return {}


@pytest.fixture
def world(monkeypatch):
    from agents import director as director_mod
    fake = FakeStore()
    monkeypatch.setattr(director_mod, 'store', fake)
    monkeypatch.setattr(config, 'DRY_RUN', False)
    personas = [Persona(MARIE, 'Marie Konda', 'm@example.com', 'Tidy neighbour', 'Calm'),
                Persona(JOE, 'Jo Rodan', 'j@example.com', 'Fitness in the park', 'Casual')]
    routes, calls = {}, []
    clock = {'now': NOW}
    d = director_mod.Director(personas=personas, clock=lambda: clock['now'])
    monkeypatch.setattr(d, 'api', lambda pid: FakeApi(routes, calls, pid))
    d.sphere_personas = {SPHERE: [MARIE, JOE]}
    d.spheres = {SPHERE: {'name': 'Riverside Commons', 'description': 'A neighbourhood', 'projects': []}}
    return SimpleNamespace(d=d, store=fake, routes=routes, calls=calls, clock=clock)


def test_a_real_acceptance_is_confirmed_through_the_api(world):
    w = world
    w.routes[('GET', '/api/notifications')] = lambda who: {'notifications': [{
        'notification_id': 'n1', 'created_at': '2026-11-20T09:59:00', 'type': 'opening_accepted',
        'actor_id': REAL, 'actor_is_agent': False, 'link': '/opening?id=00000000-0000-0000-0000-0000000000aa',
        'is_read': False}]} if who == MARIE else {'notifications': []}
    w.d.openings = {'00000000-0000-0000-0000-0000000000aa': {'sphere_id': SPHERE, 'title': 'Tool board'}}
    w.routes[('GET', '/api/openings/00000000-0000-0000-0000-0000000000aa')] = {
        'title': 'Tool board', 'pending_acceptances': [{'accepter_id': REAL, 'accepter_name': 'Ada'}]}

    w.store.settings['baseline:inbox'] = '2026-11-19T00:00:00'     # past the first pass
    events = w.d.observe_inbox()
    w.d.plan_round(events)
    assert [t['action'] for t in w.store.queue] == ['confirm']
    assert ('p-marie', 'POST', '/api/notifications/read',
            {'created_at': '2026-11-20T09:59:00', 'notification_id': 'n1'}) in w.calls

    w.clock['now'] = NOW + timedelta(minutes=10)
    for task in w.store.due(w.clock['now']):
        w.d.run_task(task)
    assert (MARIE, 'POST', '/api/openings/00000000-0000-0000-0000-0000000000aa/confirm',
            {'accepter_id': REAL}) in w.calls
    assert w.store.queue == [] and "confirmed Ada's acceptance" in w.store.log[-1][2]


def test_nothing_outside_demo_spheres(world):
    w = world
    w.d.openings = {}
    w.routes[('GET', '/api/openings/x')] = {'sphere_id': 'real-sphere'}
    n = {'notification_id': 'n2', 'created_at': '2026-11-20T09:00:00', 'type': 'opening_accepted',
         'actor_id': REAL, 'actor_is_agent': False, 'link': '/opening?id=x', 'is_read': False}
    assert w.d._from_notification(MARIE, n) is None


def test_dry_run_only_logs(world, monkeypatch):
    w = world
    monkeypatch.setattr(config, 'DRY_RUN', True)
    w.store.enqueue(NOW, JOE, 'follow', {'user_id': REAL})
    w.d.run_task(w.store.queue[0])
    assert not [c for c in w.calls if c[1] == 'POST']
    assert w.store.log[-1][2].startswith('dry run: would follow')


def test_following_back_never_unfollows(world):
    w = world
    w.routes[('GET', f'/api/users/{REAL}')] = {'name': 'Ada', 'is_following': True}
    assert w.d.do_follow(w.d.personas[JOE], {'user_id': REAL}) == 'already follows Ada'
    assert not [c for c in w.calls if c[1] == 'POST']


def test_a_receipt_is_written_with_the_personas_own_cards(world):
    w = world
    xid = 'x1'
    w.routes[('GET', f'/api/exchange/{xid}')] = {'is_initiator': False, 'is_other': True, 'exchange': {
        'exchange_description': 'Fence rebuild', 'exchange_long_description': 'We reset the posts.',
        'initiator_name': 'Ada', 'other_user_name': 'Marie Konda', 'source_service_id': None}}
    w.routes[('GET', f'/api/value_cards/{MARIE}')] = [{'card_id': 'c1', 'title': 'Intentional space', 'color_key': 'sage'}]
    written = SimpleNamespace(text='It meant a lot.', frankl_mode='experiential', card_ids=['c1', 'not-mine'])
    w.d._writer = SimpleNamespace(receipt=lambda *a, **k: written)
    detail = w.d.do_write_side(w.d.personas[MARIE], {'exchange_id': xid, 'side': 'receipt'})
    post = next(c for c in w.calls if c[1] == 'POST')
    assert post[2] == f'/api/exchange/{xid}/comment'
    assert post[3]['type'] == 'gratitude' and post[3]['card_ids'] == ['c1'] and post[3]['frankl_mode'] == 'experiential'
    assert 'receipt' in detail


def test_the_daily_budget_holds_writing_back(world, monkeypatch):
    w = world
    monkeypatch.setattr(w.store, 'usage_today', lambda: {'claude_calls': config.DAILY_CLAUDE_CALLS, 'images': 0})
    w.store.enqueue(NOW, JOE, 'post_opening', {'sphere_id': SPHERE, 'kind': 'offer'})
    task = w.store.queue[0]
    w.d.run_task(task)
    assert task in w.store.queue and task['due_at'] > NOW       # postponed, not run


def test_the_first_inbox_pass_answers_nothing_old(world):
    w = world
    w.routes[('GET', '/api/notifications')] = {'notifications': [{
        'notification_id': 'old', 'created_at': '2026-09-12T00:33:41', 'type': 'new_follower',
        'actor_id': REAL, 'actor_is_agent': False, 'link': '/user?id=x', 'is_read': False}]}
    assert w.d.observe_inbox() == []
    assert 'baseline:inbox' in w.store.settings
    assert any(c[2] == '/api/notifications/read' for c in w.calls)     # cleared, not answered


def test_a_message_is_answered_and_read(world):
    w = world
    w.routes[('GET', '/api/notifications')] = lambda who: {'notifications': [{
        'notification_id': 'm1', 'created_at': '2026-11-20T09:59:00', 'type': 'message', 'actor_id': REAL,
        'actor_is_agent': False, 'link': f'/messages?with={REAL}', 'is_read': False}]} if who == MARIE else {'notifications': []}
    w.routes[('GET', f'/api/messages/{REAL}')] = {'can_send': True, 'person': {'id': REAL, 'name': 'Ada'}, 'messages': [
        {'id': 'a1', 'text': 'Is your shed still a mess?', 'mine': False, 'about': None},
        {'id': 'a2', 'text': 'Are you a real person?', 'mine': False, 'about': {'title': 'Shed sorting'}}]}
    asked = []
    w.d._writer = SimpleNamespace(answer=lambda *a: asked.append(a) or SimpleNamespace(text='I am an AI persona here.'))
    w.store.settings['baseline:inbox'] = '2026-11-19T00:00:00'
    w.d.plan_round(w.d.observe_inbox())
    assert [t['action'] for t in w.store.queue] == ['answer_message']
    w.clock['now'] = NOW + timedelta(minutes=5)
    for task in w.store.due(w.clock['now']):
        w.d.run_task(task)
    persona, name, history, about = asked[0]
    assert name == 'Ada' and history[-1] == (False, 'Are you a real person?') and about == 'Shed sorting'
    assert (MARIE, 'POST', f'/api/messages/{REAL}', {'text': 'I am an AI persona here.'}) in w.calls
    assert (MARIE, 'POST', f'/api/messages/{REAL}/read', {'up_to': 'a2'}) in w.calls


def test_nothing_is_answered_twice(world):
    w = world
    w.routes[('GET', f'/api/messages/{REAL}')] = {'can_send': True, 'person': {'id': REAL, 'name': 'Ada'}, 'messages': [
        {'id': 'a1', 'text': 'Hello', 'mine': False}, {'id': 'm1', 'text': 'Hello Ada', 'mine': True}]}
    w.d._writer = SimpleNamespace(answer=lambda *a: pytest.fail('nothing should be written'))
    assert w.d.do_answer_message(w.d.personas[MARIE], {'person_id': REAL}) == 'nothing to answer'
    assert not [c for c in w.calls if c[1] == 'POST']


def test_a_post_can_ask_for_its_banner(world):
    w = world
    w.routes[('POST', '/api/openings')] = {'service_id': 'o-new'}
    w.d._writer = SimpleNamespace(opening=lambda *a, **k: SimpleNamespace(
        title='Long ladder free to borrow', description='Knock on my door.'))
    w.d._illustrator = SimpleNamespace(banner=lambda subject: b'jpeg-bytes')
    w.d._adopt = lambda image: image
    detail = w.d.do_post_opening(w.d.personas[JOE], {'sphere_id': SPHERE, 'kind': 'offer', 'banner': True})
    assert ('p-joe', 'UPLOAD', '/api/openings/o-new/image', len(b'jpeg-bytes')) in w.calls
    assert 'with a banner' in detail
    w.calls.clear()
    w.routes[('POST', '/api/openings')] = {'service_id': 'o-two'}
    detail = w.d.do_post_opening(w.d.personas[JOE], {'sphere_id': SPHERE, 'kind': 'need', 'banner': False})
    assert not any(c[1] == 'UPLOAD' for c in w.calls) and 'banner' not in detail


# ── Volunteering (docs/plans/2026-12-02-volunteering-design.md, "The personas") ──
def test_a_persona_ticks_what_an_opening_asks_when_taking_it_up(world):
    w = world
    w.routes[('GET', '/api/openings/o-1')] = {
        'title': 'Creek planting', 'requirements': ['Bring gloves'],
        'checklist': {'title': 'Site safety', 'items': [{'words': 'I read the safety notes'}]}}
    w.d.do_accept(w.d.personas[MARIE], {'service_id': 'o-1'})
    assert (MARIE, 'POST', '/api/openings/o-1/accept', {'ticks': ['Bring gloves', 'I read the safety notes']}) in w.calls


def test_a_persona_post_says_its_kind_and_time(world):
    w = world
    w.routes[('POST', '/api/openings')] = {'service_id': 'o-new'}
    w.d._writer = SimpleNamespace(opening=lambda *a, **k: SimpleNamespace(
        title='Help at the creek', description='Planting morning.', kind='help', time_commitment='About 3 h, once'))
    w.d.do_post_opening(w.d.personas[JOE], {'sphere_id': SPHERE, 'kind': 'need', 'banner': False})
    sent = next(c[3] for c in w.calls if c[1] == 'POST' and c[2] == '/api/openings')
    assert (sent['kind'], sent['time_commitment']) == ('help', 'About 3 h, once')


def test_a_persona_goes_to_a_demo_event_and_checks_in_on_the_day(world):
    w = world
    eid = '00000000-0000-0000-0000-0000000000ee'
    starts = NOW + timedelta(days=2)
    w.routes[('GET', f'/api/events/{eid}')] = {
        'id': eid, 'title': 'Working bee', 'is_demo': True, 'sphere_id': SPHERE, 'spots': 5,
        'times': [{'day': starts.date().isoformat(), 'starts_at': starts.isoformat(), 'spots_left': 3}]}
    n = {'notification_id': 'n9', 'created_at': '2026-11-20T09:59:00', 'type': 'event_new', 'actor_id': REAL,
         'actor_is_agent': False, 'link': f'/event?id={eid}', 'is_read': False}
    e = w.d._from_notification(MARIE, n)
    assert (e.kind, e.sphere_id, e.ref) == ('event_new', SPHERE, {'event_id': eid})

    w.d.rng.random = lambda: 0.9                     # going, not maybe
    detail = w.d.do_reply_event(w.d.personas[JOE], {'event_id': eid})
    assert (JOE, 'POST', f'/api/events/{eid}/reply', {'day': starts.date().isoformat(), 'answer': 'going'}) in w.calls
    assert 'said going' in detail
    task = w.store.queue[-1]
    assert task['action'] == 'checkin' and task['due_at'] >= starts
    w.d.do_checkin(w.d.personas[JOE], task['payload'])
    assert (JOE, 'POST', f'/api/events/{eid}/checkin', {'day': starts.date().isoformat()}) in w.calls


def test_personas_stay_out_of_events_outside_demo_spheres(world):
    w = world
    eid = '00000000-0000-0000-0000-0000000000ef'
    w.routes[('GET', f'/api/events/{eid}')] = {'id': eid, 'is_demo': False, 'sphere_id': 'real-sphere', 'times': []}
    n = {'notification_id': 'n10', 'created_at': '2026-11-20T09:59:00', 'type': 'event_new', 'actor_id': REAL,
         'actor_is_agent': False, 'link': f'/event?id={eid}', 'is_read': False}
    assert w.d._from_notification(MARIE, n) is None
