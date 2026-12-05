"""The picture a social network shows with a shared link (og:image): 1200 x 630,
drawn here with Pillow in the site's own look - linen paper, the header's sun,
Fraunces for the title and Hanken Grotesk for the rest (the Android app's font
files, OFL; licences beside them in app/assets/fonts).

    words on the left: the sun and LogoSphere, a coloured label (Help offered,
    Alliance...), the title in up to three lines, a line or two under it, and
    logosphere.earth at the foot
    on the right: the thing's own picture, a person's round avatar, or the sun
    on a tinted panel when it has none

A JPEG, not a PNG: WhatsApp drops previews much over 300 KB, and a photo
as PNG is several times that. Each card is made once and kept on disk under
IMAGE_CACHE_DIR/share, named by everything on it (Card.key), so a changed
title or picture makes a new one. Bump VERSION when the design changes.
"""
import hashlib
import io
import os
import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

VERSION = 1
WIDTH, HEIGHT = 1200, 630
SS = 2                                  # drawn at twice the size, then scaled down: smooth edges

FONTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'fonts')

PAPER = (243, 236, 218)
PAPER_DEEP = (235, 224, 198)
INK = (35, 42, 29)
INK_SOFT = (84, 89, 63)
INK_FAINT = (125, 123, 98)
CREAM = (251, 246, 234)
TONES = {   # label fill, label text, panel tint
    'terracotta': ((194, 100, 60), CREAM, (238, 214, 196)),
    'honey': ((217, 162, 63), (58, 40, 8), (242, 224, 186)),
    'moss': ((70, 88, 58), CREAM, (222, 226, 200)),
    'leaf': ((111, 138, 79), CREAM, (224, 230, 204)),
}
SUN = (194, 100, 60)
SUN_DEEP = (166, 79, 44)

# Left column and right panel, in final pixels.
MARGIN = 72
PANEL = (704, 56, 1144, 574)
TEXT_RIGHT = PANEL[0] - 48

# Pictographs no font here draws (they'd come out as boxes).
_NO_GLYPH = re.compile('[\U0001F000-\U0001FFFF☀-➿️‍⃣\U000E0000-\U000E007F]')


@dataclass(frozen=True)
class Card:
    eyebrow: str                # the label: 'Help offered', 'Alliance', ...
    title: str
    lines: tuple = ()           # under the title: 'in Repair Café', 'Melbourne'
    tone: str = 'moss'
    picture: bytes = None       # the thing's own picture, any format Pillow reads
    round_picture: bool = False # a person's avatar: a circle, initials when there's no picture

    def key(self):
        h = hashlib.sha256(f'v{VERSION}|{self.eyebrow}|{self.title}|{"|".join(self.lines)}|{self.tone}|'
                           f'{self.round_picture}'.encode('utf-8'))
        if self.picture:
            h.update(hashlib.sha256(self.picture).digest())
        return h.hexdigest()[:32]


def clean(text):
    return ' '.join(_NO_GLYPH.sub('', text or '').split())


@lru_cache(maxsize=32)
def _font(family, size, weight):
    if family == 'fraunces':
        font = ImageFont.truetype(os.path.join(FONTS, 'fraunces.ttf'), size)
        # Optical size, weight, softness, wonky.
        font.set_variation_by_axes([min(144, max(9, size // SS)), weight, 30, 0])
    else:
        font = ImageFont.truetype(os.path.join(FONTS, 'hanken_grotesk.ttf'), size)
        font.set_variation_by_axes([weight])
    return font


def _wrap(text, font, width, max_lines):
    """Lines that fit `width`, at most max_lines; the last ends in … when cut."""
    words, lines, cur = text.split(), [], ''
    for word in words:
        while font.getlength(word) > width:             # a word longer than a line
            cut = len(word)
            while cut > 1 and font.getlength(word[:cut]) > width:
                cut -= 1
            if cur:
                lines.append(cur)
                cur = ''
            lines.append(word[:cut])
            word = word[cut:]
        trial = f'{cur} {word}'.strip()
        if font.getlength(trial) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and font.getlength(last + '…') > width:
            last = last[:-1].rstrip()
        lines = lines[:max_lines - 1] + [last.rstrip(' ,.;:-') + '…']
    return lines


def _sun(draw, cx, cy, size, colour):
    """The header's BrandMark (a 32-unit viewBox) centred on cx, cy."""
    s = size / 32
    p = lambda x, y: (cx + (x - 16) * s, cy + (y - 16) * s)      # noqa: E731
    r = 6.5 * s
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colour)
    w = 2.2 * s
    for a, b in (((16, 2.5), (16, 6)), ((16, 26), (16, 29.5)), ((29.5, 16), (26, 16)), ((6, 16), (2.5, 16)),
                 ((25.5, 6.5), (23.1, 8.9)), ((8.9, 23.1), (6.5, 25.5)), ((25.5, 25.5), (23.1, 23.1)),
                 ((8.9, 8.9), (6.5, 6.5))):
        (x1, y1), (x2, y2) = p(*a), p(*b)
        draw.line((x1, y1, x2, y2), fill=colour, width=round(w))
        for x, y in ((x1, y1), (x2, y2)):                         # round caps
            draw.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=colour)


def _picture(data):
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        return img.convert('RGB')
    except Exception:
        return None                     # an SVG avatar, or something broken: drawn without it


def _initials(title):
    parts = [w for w in re.split(r'\s+', clean(title)) if w[:1].isalnum()]
    return ''.join(w[0] for w in parts[:2]).upper() or '?'


def render(card):
    """The card as JPEG bytes."""
    W, H = WIDTH * SS, HEIGHT * SS
    img = Image.new('RGB', (W, H), PAPER)
    draw = ImageDraw.Draw(img)
    fill, on_fill, tint = TONES.get(card.tone, TONES['moss'])
    x0, y0, x1, y1 = (v * SS for v in PANEL)

    # Right: the picture, the avatar, or the sun on a tinted panel.
    pic = _picture(card.picture) if card.picture else None
    if card.round_picture:
        d = 400 * SS
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        box = (cx - d // 2, cy - d // 2, cx + d // 2, cy + d // 2)
        ring = 14 * SS
        draw.ellipse((box[0] - ring, box[1] - ring, box[2] + ring, box[3] + ring), fill=tint)
        if pic:
            face = ImageOps.fit(pic, (d, d), Image.LANCZOS)
            mask = Image.new('L', (d, d), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, d - 1, d - 1), fill=255)
            img.paste(face, box[:2], mask)
        else:
            draw.ellipse(box, fill=fill)
            letters = _initials(card.title)
            font = _font('fraunces', 150 * SS, 600)
            draw.text((cx, cy), letters, font=font, fill=on_fill, anchor='mm')
    elif pic:
        w, h = x1 - x0, y1 - y0
        photo = ImageOps.fit(pic, (w, h), Image.LANCZOS)
        mask = Image.new('L', (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=30 * SS, fill=255)
        img.paste(photo, (x0, y0), mask)
    else:
        draw.rounded_rectangle((x0, y0, x1, y1), radius=30 * SS, fill=tint)
        _sun(draw, (x0 + x1) / 2, (y0 + y1) / 2, 300 * SS, SUN)

    # Left: the sun and LogoSphere.
    left, right = MARGIN * SS, TEXT_RIGHT * SS
    _sun(draw, left + 22 * SS, 84 * SS, 46 * SS, SUN)
    word_a, word_b = _font('fraunces', 36 * SS, 500), _font('fraunces', 36 * SS, 700)
    bx = left + 56 * SS
    draw.text((bx, 84 * SS), 'Logo', font=word_a, fill=INK, anchor='lm')
    draw.text((bx + word_a.getlength('Logo'), 84 * SS), 'Sphere', font=word_b, fill=SUN_DEEP, anchor='lm')

    # The label.
    y = 158 * SS
    eyebrow = clean(card.eyebrow).upper()
    if eyebrow:
        font = _font('hanken', 21 * SS, 700)
        spacing = 2.2 * SS
        text_w = sum(font.getlength(ch) for ch in eyebrow) + spacing * (len(eyebrow) - 1)
        pad_x, h = 18 * SS, 42 * SS
        draw.rounded_rectangle((left, y, left + text_w + 2 * pad_x, y + h), radius=h // 2, fill=fill)
        x = left + pad_x
        for ch in eyebrow:
            draw.text((x, y + h / 2), ch, font=font, fill=on_fill, anchor='lm')
            x += font.getlength(ch) + spacing
        y += h + 30 * SS

    # The title: as large as fits in three lines.
    title = clean(card.title) or 'LogoSphere'
    width = right - left
    for size in (74, 66, 58, 52, 46):
        font = _font('fraunces', size * SS, 600)
        lines = _wrap(title, font, width, 3)
        if len(lines) <= 3 and '…' not in lines[-1]:
            break
    line_h = round(size * SS * 1.12)
    for line in lines:
        draw.text((left, y), line, font=font, fill=INK, anchor='la')
        y += line_h
    y += 18 * SS

    # Under it.
    small = _font('hanken', 29 * SS, 500)
    for text in card.lines[:2]:
        text = clean(text)
        if not text:
            continue
        line = _wrap(text, small, width, 1)[0]
        if y + 34 * SS > 540 * SS:
            break
        draw.text((left, y), line, font=small, fill=INK_SOFT, anchor='la')
        y += 42 * SS

    # The address at the foot.
    foot = _font('hanken', 25 * SS, 600)
    draw.line((left, 548 * SS, left + 40 * SS, 548 * SS), fill=fill, width=4 * SS)
    draw.text((left + 56 * SS, 548 * SS), 'logosphere.earth', font=foot, fill=INK_FAINT, anchor='lm')

    out = io.BytesIO()
    img.resize((WIDTH, HEIGHT), Image.LANCZOS).save(out, 'JPEG', quality=88, optimize=True, progressive=True)
    return out.getvalue()


def _cache_dir():
    root = os.environ.get('IMAGE_CACHE_DIR') or os.path.join(tempfile.gettempdir(), 'logosphere-image-cache')
    path = os.path.join(root, 'share')
    os.makedirs(path, exist_ok=True)
    return path


def jpeg(card):
    """The card's JPEG, made once and then read from disk (drawn each time if
    the disk can't keep it)."""
    try:
        path = os.path.join(_cache_dir(), card.key() + '.jpg')
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        pass
    except OSError:
        return render(card)
    data = render(card)
    try:
        tmp = f'{path}.{os.getpid()}.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        pass
    return data
