# The words and pictures of link previews (app/utils/share_meta.py,
# app/utils/share_card.py), without a request.
import io

import pytest


@pytest.fixture
def meta(app):          # app: share_meta reads spheres through the database
    from app.utils import share_meta
    return share_meta


def test_words_are_escaped_and_the_image_is_absolute(meta):
    m = meta.Meta('Tea & "cake" <b>', 'Bring a <cup>', '/api/share/page/home.jpg?v=1', 'alt', path='/about')
    head = '\n'.join(meta.tags(m, 'https://logosphere.earth'))
    assert '<title>Tea &amp; &quot;cake&quot; &lt;b&gt;</title>' in head
    assert 'content="Bring a &lt;cup&gt;"' in head and '<b>' not in head
    assert '<meta property="og:image" content="https://logosphere.earth/api/share/page/home.jpg?v=1" />' in head
    assert '<link rel="canonical" href="https://logosphere.earth/about" />' in head


def test_the_block_is_replaced_and_nothing_else(meta):
    html = ('<head>\n<meta charset="UTF-8" />\n<!-- share:start (default) -->\n<title>Old</title>\n'
            '<!-- share:end -->\n<link rel="icon" href="/favicon.svg" />\n</head><body>x</body>')
    out = meta.inject(html, meta.describe('/privacy'), 'https://logosphere.earth')
    assert 'Old' not in out and out.count('<title>') == 1 and 'What we keep, and why · LogoSphere' in out
    assert out.startswith('<head>\n<meta charset="UTF-8" />') and out.endswith('</head><body>x</body>')
    assert '/favicon.svg' in out and '<!-- share:end -->' in out
    # An older build without the markers still gets one title and the tags.
    old = meta.inject('<head><title>Old</title></head>', meta.describe('/'), 'https://x')
    assert 'Old' not in old and old.count('<title>') == 1 and 'og:image' in old


def test_addresses_are_read_as_the_app_reads_them(meta):
    assert meta.describe('/about/').path == '/about'
    assert meta.describe('//how-it-works?ref=x').title == 'Favors, remembered: how LogoSphere works'
    home = meta.describe('/no-such-page')
    assert home.path is None and home.doc_title == 'LogoSphere' and not home.noindex
    for uri in ('/opening', '/opening?id=not-an-id', '/user?id=00000000-0000-0000-0000-000000000000'):
        unshown = meta.describe(uri)
        assert unshown.noindex and unshown.path is None and 'private.jpg' in unshown.image, uri


def test_labels_and_snippets(meta):
    assert meta.opening_label('help', 'need') == 'Help wanted'
    assert meta.opening_label('lend', 'offer') == 'To lend'
    assert meta.opening_label(None, 'request') == 'Need'
    text = 'word ' * 100
    cut = meta.snippet(text, 60)
    assert len(cut) <= 60 and cut.endswith('…') and '  ' not in cut
    assert meta.snippet('  short\n text ') == 'short text'


def test_a_card_is_a_small_jpeg_of_the_right_size(meta):
    from PIL import Image
    from app.utils import share_card
    card = share_card.Card('Help wanted', 'A very long title that has to wrap over several lines to fit the card '
                           'without running off its edge 🌱', ('in Riverside Commons · Zagreb', 'from Marie'), 'honey')
    data = share_card.render(card)
    image = Image.open(io.BytesIO(data))
    assert image.format == 'JPEG' and image.size == (1200, 630)
    assert len(data) < 300_000
    assert card.key() != share_card.Card('Offer', card.title, card.lines, 'honey').key()
    for page in meta.CARD_PAGES.values():
        assert Image.open(io.BytesIO(share_card.render(page.card()))).size == (1200, 630), page.slug
