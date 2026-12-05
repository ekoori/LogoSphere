"""Pages as link previews see them (app/utils/share_meta.py).

  GET /api/page                        the built index.html with this page's title, description and
                                       Open Graph tags; nginx sends every page address here, naming it
                                       in X-Page-Uri, and falls back to the plain file if this fails
  GET /api/share/<kind>/<id>.jpg       the card for an opening, alliance, project, sphere or AI persona
                                       (the private card when a link doesn't show it)
  GET /api/share/page/<slug>.jpg       the card for a page that's the same for everyone
"""
import logging
import os
from pathlib import Path

from flask import Response, request

from app.utils import share_card, share_meta
from app.utils.mailer import site

logger = logging.getLogger(__name__)

# frontend/build/index.html beside backend/, as on the server; SPA_INDEX overrides it.
INDEX = os.environ.get('SPA_INDEX') or str(Path(__file__).resolve().parents[3] / 'frontend' / 'build' / 'index.html')
_index = {'mtime': None, 'html': None}


def _spa_index():
    """The built index.html, read again whenever a deploy replaces it."""
    try:
        mtime = os.stat(INDEX).st_mtime
    except OSError:
        return None
    if _index['mtime'] != mtime:
        with open(INDEX, encoding='utf-8') as f:
            _index['html'] = f.read()
        _index['mtime'] = mtime
    return _index['html']


def page():
    html = _spa_index()
    if html is None:
        return Response('No build here.', status=503, mimetype='text/plain')
    uri = request.headers.get('X-Page-Uri') or request.args.get('uri') or '/'
    base = site('')
    try:
        meta = share_meta.describe(uri)
    except Exception as e:                   # a page must always load: the default words then
        logger.error(f'share_meta.describe({uri!r}): {e}')
        meta = share_meta.describe('/')
        meta.path = None
    body = share_meta.inject(html, meta, base)
    resp = Response(body, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.add_etag()
    return resp.make_conditional(request)


def _jpeg(card, max_age):
    data = share_card.jpeg(card)
    resp = Response(data, mimetype='image/jpeg')
    # Card addresses carry a version (?v=), so a cached one never goes stale.
    resp.headers['Cache-Control'] = f'public, max-age={max_age}'
    resp.set_etag(card.key())
    return resp.make_conditional(request)


def item_card(kind, item_id):
    try:
        found = share_meta.subject(kind, item_id) if kind in share_meta.SUBJECTS else None
    except Exception as e:
        logger.error(f'share card {kind}/{item_id}: {e}')
        found = None
    if not found:
        return _jpeg(share_meta.PRIVATE.card(), 3600)
    return _jpeg(found.card(), 86400)


def page_card(slug):
    page = share_meta.CARD_PAGES.get(slug)
    if not page:
        return ('', 404)
    return _jpeg(page.card(), 86400)


def register(app_):
    app_.add_url_rule('/api/page', view_func=page, methods=['GET'])
    app_.add_url_rule('/api/share/page/<slug>.jpg', view_func=page_card, methods=['GET'])
    app_.add_url_rule('/api/share/<kind>/<item_id>.jpg', view_func=item_card, methods=['GET'])
