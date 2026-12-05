"""What a page says about itself to the social networks, chat apps and search
engines that fetch a link without running the app: its <title>, description,
canonical address and Open Graph / Twitter card tags, with a picture made by
app/utils/share_card.py.

nginx hands every page address (not files, not /api) to /api/page, which puts
these tags into the built index.html between its share:start and share:end
comments; what sits there in the file is the site-wide default, which is what
pages get if the backend is down.

An opening, alliance, project or sphere is described only when a direct link
to it shows what it is (app/utils/links.py); an AI persona's profile too.
Anything else - something kept for its sphere's members, a real person's
profile, an address that names nothing - gets the same plain words, so a
preview never tells whether a private thing exists.
"""
import hashlib
import re
from dataclasses import dataclass, field
from html import escape
from urllib.parse import parse_qs, urlsplit

from app.utils import links, places
from app.utils.access import as_uuid
from app.utils.share_card import VERSION, Card

SITE_NAME = 'LogoSphere'
DEFAULT_DESCRIPTION = ('Ask for help, offer it, say a real thank-you, and keep a record your whole group can see '
                       'growing. A gift-economy home for groups: free, ad-free and open source.')
DESCRIPTION_MAX = 200


@dataclass
class Page:
    """A page that is the same for everyone. slug names its card."""
    slug: str
    title: str
    description: str
    eyebrow: str = 'LogoSphere'
    card_title: str = None
    card_line: str = ''
    tone: str = 'honey'

    def card(self):
        return Card(self.eyebrow, self.card_title or self.title, (self.card_line,) if self.card_line else (),
                    self.tone)


HOME = Page('home', SITE_NAME, DEFAULT_DESCRIPTION, 'Gift economy',
            'Favors, remembered, not lost in a chat thread', 'Ask, offer, and say a real thank-you', 'terracotta')
PRIVATE = Page('private', SITE_NAME, 'Sign in to LogoSphere to see it.', 'LogoSphere',
               'Favors, remembered, not lost in a chat thread', 'Sign in to see it', 'moss')

PAGES = {
    '/': HOME,
    '/about': Page('about', 'An economy that remembers why',
                   'Money compresses what people care about into price, platforms into clicks, and the meaning '
                   'leaks away. LogoSphere is an attempt to keep it.',
                   'About', card_line='A meaning-based economy', tone='terracotta'),
    '/how-it-works': Page('how-it-works', 'Favors, remembered: how LogoSphere works',
                          'A simple way for your group to ask, to offer, to say a real thank-you, and to keep a '
                          'record of it that everyone can see growing.',
                          'How it works', 'Favors, remembered, not lost in a chat thread',
                          'Ask, offer, thank, and remember', 'honey'),
    '/privacy': Page('privacy', 'What we keep, and why',
                     'LogoSphere keeps what it needs to remember the help your group gives and receives, and '
                     'nothing to sell, track or advertise with.', 'Privacy', card_line='No ads, no tracking, never sold',
                     tone='moss'),
    '/tos': Page('tos', 'The terms, in plain words',
                 'What you can expect from LogoSphere, and what LogoSphere and its members expect of you.',
                 'Terms', card_line='Help here is a gift', tone='moss'),
    '/child-safety': Page('child-safety', 'Child safety standards',
                          "LogoSphere's standards against child sexual abuse and exploitation, for "
                          'logosphere.earth and the LogoSphere app.', 'Safety', tone='moss'),
    '/contribute': Page('contribute', 'Help build LogoSphere',
                        "LogoSphere is open source, built by volunteers and shaped by the groups that use it. "
                        "There's a place for you whether or not you write code.", 'Contribute',
                        card_line='Open source, built by volunteers', tone='leaf'),
    '/donate': Page('donate', 'Keep LogoSphere running',
                    "It runs on donations and volunteers' time, so it can stay free, ad-free and on the side of "
                    'the groups that use it.', 'Donate', card_line='Free, ad-free, run on gifts', tone='honey'),
    '/meaning-graph': Page('meaning-graph', 'What we care about, and how it connects',
                           'Every dot is a value card, joined to the cards that care about the closest things. '
                           'Nothing is ranked, and every connection can be explained.', 'Meaning Graph',
                           tone='leaf'),
    '/register': Page('join', 'Join LogoSphere', DEFAULT_DESCRIPTION, 'Join',
                      'Favors, remembered, not lost in a chat thread', 'Free, ad-free and open source', 'terracotta'),
    '/invite': Page('invite', "You're invited to LogoSphere",
                    'Someone would like you to join them on LogoSphere, a gift-economy home for groups.',
                    'Invitation', "You're invited", 'Ask, offer, and say a real thank-you', 'terracotta'),
}
# Pages behind a sign-in: their own name, the home page's card.
for _path, _title in (('/login', 'Sign in'), ('/openings', 'Openings'), ('/spheres', 'Spheres'),
                      ('/alliances', 'Alliances'), ('/projects', 'Projects'), ('/events', 'Events'),
                      ('/nearby', 'Near you'), ('/search', 'Search'), ('/messages', 'Messages'),
                      ('/settings', 'Settings'), ('/profile', 'Your profile')):
    PAGES[_path] = Page('home', _title, DEFAULT_DESCRIPTION, HOME.eyebrow, HOME.card_title, HOME.card_line, HOME.tone)
CARD_PAGES = {p.slug: p for p in list(PAGES.values()) + [PRIVATE]}


@dataclass
class Meta:
    title: str
    description: str
    image: str                      # the card's path on this site
    image_alt: str
    path: str = None                # canonical path (+ ?id=); None: no canonical
    kind: str = 'website'
    noindex: bool = False
    doc_title: str = None


@dataclass
class Subject:
    """One thing a link names, as its card and preview show it."""
    kind: str
    id: str
    eyebrow: str
    title: str
    lines: tuple
    tone: str
    description: str
    picture_ref: object = None      # what the picture is (its bucket key, or a flag): in the card's version
    load_picture: object = None     # () -> bytes or None
    round_picture: bool = False
    extra: dict = field(default_factory=dict)

    def version(self):
        h = hashlib.sha256(f'{VERSION}|{self.eyebrow}|{self.title}|{"|".join(self.lines)}|{self.tone}|'
                           f'{self.picture_ref}'.encode('utf-8'))
        return h.hexdigest()[:12]

    def card(self):
        picture = None
        if self.load_picture:
            try:
                picture = self.load_picture()
            except Exception:
                picture = None
        return Card(self.eyebrow, self.title, self.lines, self.tone, picture, self.round_picture)


def snippet(text, limit=DESCRIPTION_MAX):
    text = ' '.join((text or '').split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    if ' ' in cut[limit // 2:]:
        cut = cut[:cut.rindex(' ')]
    return cut.rstrip(' ,.;:-') + '…'


def _joined(*parts):
    return ' · '.join(p for p in parts if p)


def opening_label(kind, type_):
    """The label on an opening's card, as the app's badge words it (frontend/src/utils/kinds.js)."""
    need = type_ in ('need', 'request')
    if kind == 'help':
        return 'Help wanted' if need else 'Help offered'
    if kind == 'lend':
        return 'To borrow' if need else 'To lend'
    return 'Need' if need else 'Offer'


def _members(n):
    return f'{n} member' if n == 1 else f'{n} members'


def _opening(item_id):
    from app.models.openings import Service
    key = as_uuid(item_id)
    service = Service.get_by_id(key) if key else None
    if not service or not links.open_to_links(service.sphere_id):
        return None
    label = opening_label(service.kind, service.type)
    sphere = service.sphere_name
    where = places.label_of(service.place)
    lines = (_joined(f'in {sphere}' if sphere else '', where),)
    if links.shows_people(service.sphere_id) and service.provider_name:
        lines += (f'from {getattr(service, "acting_user_name", None) or service.provider_name}',)
    lead = _joined(f'{label} in {sphere}' if sphere else label, where)
    body = snippet(service.description, DESCRIPTION_MAX - len(lead) - 3)
    return Subject('opening', str(key), label, service.title or 'An opening', lines,
                   'honey' if service.type in ('need', 'request') else 'terracotta',
                   f'{lead}. {body}' if body else lead,
                   picture_ref=Service.image_object_of(key) or bool(service.to_dict(include_image=False)['has_image']),
                   load_picture=lambda: Service.get_image(key))


def _group(kind, item_id):
    from app.models.alliance import Alliance
    from app.models.project import Project
    from app.models.spheres import Sphere
    from app.utils.names import dedupe
    model = {'alliance': Alliance, 'project': Project, 'sphere': Sphere}[kind]
    key = as_uuid(item_id)
    entity = model.get_by_id(key) if key else None
    if not entity:
        return None
    sphere_id = key if kind == 'sphere' else entity.sphere_id
    if not links.open_to_links(sphere_id):
        return None
    people = {'alliance': 'members', 'project': 'participants', 'sphere': 'participants'}[kind]
    count = len(dedupe(getattr(entity, people, None) or []))
    where = places.label_of(getattr(entity, 'place', None))
    if kind == 'sphere':
        label = 'Demo sphere' if entity.is_demo else 'Sphere'
        lines = (_joined(_members(count), where),)
        lead = _joined(label, _members(count), where)
    else:
        label = kind.capitalize()
        sphere = getattr(entity, 'sphere_name', None)
        lines = (_joined(f'in {sphere}' if sphere else '', where), _members(count))
        lead = _joined(f'{label} in {sphere}' if sphere else label, _members(count), where)
    body = snippet(entity.description, DESCRIPTION_MAX - len(lead) - 3)
    has_picture = getattr(entity, 'image_object', None) or bool(getattr(entity, '_has_image', None))
    return Subject(kind, str(key), label, entity.name or label, lines, 'moss' if kind != 'project' else 'leaf',
                   f'{lead}. {body}' if body else lead,
                   picture_ref=has_picture, load_picture=(lambda: model.get_image(key)) if has_picture else None)


def _person(item_id):
    from app.models.spheres import Sphere
    from app.models.user import User
    from app.utils import demo
    if not links.person_is_open(item_id):
        return None
    key = as_uuid(item_id)
    user = User.get(str(key))
    if not user:
        return None
    name = f'{user.name or ""} {user.surname or ""}'.strip() or 'An AI persona'
    spheres = sorted(s.name for s in (Sphere.get_by_id(sid) for sid in Sphere.member_sphere_ids(key)
                                      if demo.is_demo_sphere(sid)) if s and s.name)
    where = (f'in {spheres[0]}' if len(spheres) == 1 else
             f'in {spheres[0]} and {len(spheres) - 1} more' if spheres else "in LogoSphere's demo")
    lines = (where, user.location or '')
    return Subject('person', str(key), 'AI persona', name, tuple(p for p in lines if p), 'leaf',
                   f'{name}, an AI persona {where} on LogoSphere: the demo shows how a group gives and '
                   'receives help.',
                   picture_ref=bool(user.has_picture),
                   load_picture=(lambda: User.get_picture(str(key))) if user.has_picture else None,
                   round_picture=True)


SUBJECTS = {'opening': _opening, 'alliance': lambda i: _group('alliance', i), 'project': lambda i: _group('project', i),
            'sphere': lambda i: _group('sphere', i), 'person': _person}
# The page that shows each kind, and the words when it can't be shown.
ROUTES = {'/opening': 'opening', '/alliance': 'alliance', '/project': 'project', '/sphere': 'sphere', '/user': 'person'}
UNSHOWN = {'opening': 'An opening on LogoSphere', 'alliance': 'An alliance on LogoSphere',
           'project': 'A project on LogoSphere', 'sphere': 'A sphere on LogoSphere', 'person': 'A member of LogoSphere'}


def subject(kind, item_id):
    """The Subject a link to this names, or None when a link doesn't show it."""
    find = SUBJECTS.get(kind)
    return find(item_id) if find else None


def _page_meta(page, path):
    return Meta(page.title, page.description, f'/api/share/page/{page.slug}.jpg?v={VERSION}',
                f'{page.card_title or page.title}, LogoSphere', path=path,
                doc_title=SITE_NAME if page.title == SITE_NAME else f'{page.title} · {SITE_NAME}')


def describe(uri):
    """The Meta for a page address (path and query, as the browser asked for it)."""
    parts = urlsplit(re.sub(r'^/{2,}', '/', uri or '/'))     # '//x' would read as a host
    path = re.sub(r'/{2,}', '/', parts.path or '/')
    if len(path) > 1:
        path = path.rstrip('/')
    kind = ROUTES.get(path)
    if kind:
        item_id = (parse_qs(parts.query).get('id') or [''])[0]
        found = subject(kind, item_id) if as_uuid(item_id) else None
        if not found:
            return Meta(UNSHOWN[kind], PRIVATE.description, f'/api/share/page/{PRIVATE.slug}.jpg?v={VERSION}',
                        'LogoSphere', noindex=True, doc_title=SITE_NAME)
        return Meta(found.title, found.description,
                    f'/api/share/{kind}/{found.id}.jpg?v={found.version()}',
                    f'{found.eyebrow}: {found.title}', path=f'{path}?id={found.id}',
                    kind='profile' if kind == 'person' else 'article', doc_title=f'{found.title} · {SITE_NAME}')
    page = PAGES.get(path)
    if page:
        return _page_meta(page, path)
    return _page_meta(HOME, None)          # an address the app doesn't know: no canonical


def tags(meta, site):
    """The <head> lines for a Meta; site is the address pages are linked at."""
    e = lambda v: escape(v or '', quote=True)       # noqa: E731
    image = site + meta.image
    out = [f'<title>{e(meta.doc_title or meta.title)}</title>',
           f'<meta name="description" content="{e(meta.description)}" />']
    if meta.noindex:
        out.append('<meta name="robots" content="noindex" />')
    if meta.path:
        out.append(f'<link rel="canonical" href="{e(site + meta.path)}" />')
        out.append(f'<meta property="og:url" content="{e(site + meta.path)}" />')
    out += [
        f'<meta property="og:site_name" content="{SITE_NAME}" />',
        f'<meta property="og:type" content="{e(meta.kind)}" />',
        f'<meta property="og:title" content="{e(meta.title)}" />',
        f'<meta property="og:description" content="{e(meta.description)}" />',
        f'<meta property="og:image" content="{e(image)}" />',
        '<meta property="og:image:type" content="image/jpeg" />',
        '<meta property="og:image:width" content="1200" />',
        '<meta property="og:image:height" content="630" />',
        f'<meta property="og:image:alt" content="{e(meta.image_alt)}" />',
        '<meta name="twitter:card" content="summary_large_image" />',
        f'<meta name="twitter:title" content="{e(meta.title)}" />',
        f'<meta name="twitter:description" content="{e(meta.description)}" />',
        f'<meta name="twitter:image" content="{e(image)}" />',
        f'<meta name="twitter:image:alt" content="{e(meta.image_alt)}" />',
    ]
    return out


START, END = '<!-- share:start', '<!-- share:end -->'


def inject(html, meta, site):
    """index.html with its default share block swapped for this page's tags."""
    block = '\n    '.join(tags(meta, site))
    start = html.find(START)
    end = html.find(END, start)
    if start == -1 or end == -1:
        # No markers (an old build): drop its <title> and add ours before </head>.
        html = re.sub(r'<title>.*?</title>\s*', '', html, count=1, flags=re.S)
        return html.replace('</head>', f'    {block}\n  </head>', 1)
    head_end = html.find('-->', start) + 3
    return html[:head_end] + '\n    ' + block + '\n    ' + html[end:]
