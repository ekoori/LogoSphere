# What a direct link shows to someone outside (app/utils/links.py), and what
# the page and its card say to the networks that draw link previews
# (app/utils/share_meta.py, app/routes/share.py). conftest's people: Ada and
# Ben share Ada's sphere; Cy is outside it.
import uuid

import pytest

from app.routes import share
from app.utils import demo
from conftest import RIVERSIDE, USERS

TITLE = 'Links test ladder'
INDEX = ('<!DOCTYPE html><html><head><meta charset="UTF-8" />\n'
         '    <!-- share:start: the default -->\n    <title>LogoSphere</title>\n    <!-- share:end -->\n'
         '  </head><body><div id="root"></div></body></html>')


@pytest.fixture
def index(tmp_path, monkeypatch):
    """A built index.html of the test's own, whatever frontend/build holds."""
    path = tmp_path / 'index.html'
    path.write_text(INDEX, encoding='utf-8')
    monkeypatch.setattr(share, 'INDEX', str(path))
    monkeypatch.setattr(share, '_index', {'mtime': None, 'html': None})
    return path


@pytest.fixture
def opening(people):
    status, made = people['ada'].post('/api/openings', {
        'type': 'offer', 'title': TITLE, 'description': 'Eight rungs, ask any time', 'sphere_id': str(people['sphere'])})
    assert status == 201, made
    return made['service_id']


def page(client, uri):
    r = client.get('/api/page', headers={'X-Page-Uri': uri})
    assert r.status_code == 200, r.status_code
    return r.get_data(as_text=True)


def names(people):
    return [people['ada'].email, people['ben'].email, 'Test Ada', 'Test Ben', str(people['ada'].id),
            str(people['ben'].id)]


def test_a_link_shows_what_an_opening_is_never_who(app, people, opening):
    visitor = app.test_client()
    for who, r in (('visitor', visitor.get(f'/api/openings/{opening}')),
                   ('cy', people['cy'].client.get(f'/api/openings/{opening}', headers=people['cy'].headers))):
        assert r.status_code == 200, who
        body = r.get_json()
        assert body['title'] == TITLE and body['outside'] is True and body['exchanges'] == [], who
        text = r.get_data(as_text=True)
        assert not [n for n in names(people) if n in text], who
    # Seeing it is not taking part in it.
    assert people['cy'].post(f'/api/openings/{opening}/accept')[0] == 403
    assert people['cy'].post(f'/api/openings/{opening}/like', {'liked': True})[0] == 403
    status, inside = people['ben'].get(f'/api/openings/{opening}')
    assert status == 200 and not inside.get('outside')


def test_a_shared_opening_page_carries_its_own_preview(app, people, opening, index):
    visitor = app.test_client()
    html = page(visitor, f'/opening?id={opening}&utm_source=x')
    assert f'<meta property="og:title" content="{TITLE}" />' in html
    assert f'<title>{TITLE} · LogoSphere</title>' in html
    assert f'/opening?id={opening}" />' in html and 'rel="canonical"' in html
    assert 'noindex' not in html and 'summary_large_image' in html
    assert not [n for n in names(people) if n in html]
    assert html.count('<title>') == 1 and '<div id="root"></div>' in html
    image = html.split('<meta property="og:image" content="')[1].split('"')[0]
    assert image.startswith('http') and f'/api/share/opening/{opening}.jpg?v=' in image
    r = visitor.get(image[image.index('/api/'):])
    assert r.status_code == 200 and r.mimetype == 'image/jpeg' and r.data[:2] == b'\xff\xd8'
    assert 'max-age=86400' in r.headers['Cache-Control'] and len(r.data) < 300_000      # WhatsApp's limit


def test_a_sphere_can_keep_links_for_its_members(app, people, opening, index):
    ada, ben, cy, sphere = people['ada'], people['ben'], people['cy'], people['sphere']
    assert ben.patch(f'/api/spheres/{sphere}', {'link_policy': 'members'})[0] == 403        # not a manager
    assert ada.patch(f'/api/spheres/{sphere}', {'link_policy': 'everyone'})[0] == 400
    status, alliance = ada.post('/api/alliances', {'name': 'Links test alliance', 'sphere_id': str(sphere)})
    assert status == 201, alliance
    aid = alliance.get('alliance_id') or alliance.get('id')
    try:
        visitor = app.test_client()
        r = visitor.get(f'/api/alliances/{aid}')
        assert r.status_code == 200 and r.get_json()['member_count'] == 1
        assert not [n for n in names(people) if n in r.get_data(as_text=True)]
        assert visitor.get(f'/api/public/spheres/{sphere}').status_code == 200
        status, saved = ada.patch(f'/api/spheres/{sphere}', {'link_policy': 'members'})
        assert status == 200, saved
        assert ada.get(f'/api/spheres/{sphere}')[1]['link_policy'] == 'members'

        r = visitor.get(f'/api/openings/{opening}')
        assert r.status_code == 401 and r.get_json()['sign_in'] is True
        assert cy.get(f'/api/openings/{opening}')[0] == 403
        assert visitor.get(f'/api/alliances/{aid}').status_code == 401
        assert cy.get(f'/api/alliances/{aid}')[0] == 404
        assert visitor.get(f'/api/public/spheres/{sphere}').status_code == 404
        assert ben.get(f'/api/openings/{opening}')[0] == 200                               # members still see it

        # The preview says nothing of it - the same words as for no such thing.
        html = page(visitor, f'/opening?id={opening}')
        assert TITLE not in html and 'noindex' not in html.split('share:end')[1]
        assert '<meta name="robots" content="noindex" />' in html and 'rel="canonical"' not in html
        assert html == page(visitor, f'/opening?id={uuid.uuid4()}')
        card = visitor.get(f'/api/share/opening/{opening}.jpg')
        assert card.status_code == 200 and 'max-age=3600' in card.headers['Cache-Control']
        assert card.data == visitor.get(f'/api/share/opening/{uuid.uuid4()}.jpg').data
    finally:
        from app.db import session
        session.execute('DELETE FROM alliances WHERE alliance_id = %s', [uuid.UUID(str(aid))])


def test_a_sphere_link_shows_what_it_is_not_who_or_what_happens(app, people):
    r = app.test_client().get(f'/api/public/spheres/{people["sphere"]}')
    d = r.get_json()
    assert r.status_code == 200 and d['outside'] is True and d['members'] == []
    assert 'openings' not in d and 'project_list' not in d and d['project_count'] == 0
    assert not [n for n in names(people) if n in r.get_data(as_text=True)]


def test_real_people_and_their_trails_need_a_sign_in(app, people, index):
    visitor, ada = app.test_client(), people['ada']
    r = visitor.get(f'/api/users/{ada.id}')
    assert r.status_code == 401 and r.get_json()['sign_in'] is True
    assert visitor.get(f'/api/trails/{ada.id}').status_code in (401, 404)
    assert visitor.get(f'/api/value_cards/{ada.id}').status_code == 401
    html = page(visitor, f'/user?id={ada.id}')
    assert 'Test Ada' not in html and '<meta name="robots" content="noindex" />' in html
    assert people['cy'].get(f'/api/users/{ada.id}')[0] == 200                              # members may look


@pytest.fixture
def persona(api, db, keep_rows):
    """Marie as an AI persona and Riverside as a demo sphere, as on production,
    whatever this database says; put back afterwards."""
    marie = api.uid('marie')
    keep_rows('users', user_id=marie)
    keep_rows('spheres', sphere_id=RIVERSIDE)
    db.execute('UPDATE users SET is_agent = true WHERE user_id = %s', [uuid.UUID(marie)])
    db.execute('UPDATE spheres SET is_demo = true WHERE sphere_id = %s', [uuid.UUID(RIVERSIDE)])
    demo.forget()
    yield marie
    demo.forget()


def test_the_demo_shows_everything_to_anyone(app, persona, index):
    visitor = app.test_client()
    r = visitor.get(f'/api/users/{persona}')
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body['is_agent'] is True and body['outside'] is True and body['name'].startswith('Marie')
    assert 'email' not in body and USERS['marie'][0] not in r.get_data(as_text=True)
    assert visitor.get(f'/api/value_cards/{persona}').status_code == 200
    assert visitor.get(f'/api/trails/{persona}').status_code == 200
    sphere = visitor.get(f'/api/public/spheres/{RIVERSIDE}').get_json()
    assert sphere['members'] and sphere['is_public'] is True
    html = page(visitor, f'/user?id={persona}')
    assert 'AI persona' in html and 'Marie' in html and 'og:type" content="profile"' in html
    assert f'/api/share/person/{persona}.jpg?v=' in html
    card = visitor.get(f'/api/share/person/{persona}.jpg')
    assert card.status_code == 200 and 'max-age=86400' in card.headers['Cache-Control']


def test_pages_everyone_sees_have_their_own_preview(app, index):
    visitor = app.test_client()
    html = page(visitor, '/how-it-works')
    assert '<title>Favors, remembered: how LogoSphere works · LogoSphere</title>' in html
    assert '/api/share/page/how-it-works.jpg' in html and '/how-it-works" />' in html
    assert '<title>LogoSphere</title>' in page(visitor, '/no-such-page')
    assert 'rel="canonical"' not in page(visitor, '/no-such-page')
    r = visitor.get('/api/share/page/about.jpg')
    assert r.status_code == 200 and r.mimetype == 'image/jpeg'
    assert visitor.get('/api/share/page/nothing.jpg').status_code == 404


def test_a_page_loads_even_without_its_preview(app, index, monkeypatch):
    from app.utils import share_meta

    def broken(uri):
        if uri != '/':
            raise RuntimeError('database away')
        return share_meta._page_meta(share_meta.HOME, '/')
    monkeypatch.setattr(share_meta, 'describe', broken)
    html = page(app.test_client(), '/opening?id=1')
    assert '<div id="root"></div>' in html and 'rel="canonical"' not in html
