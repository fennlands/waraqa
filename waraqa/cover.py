"""The cover: the date and issue number, the paper's name, the lead photo and its headline.

A photo that's light at the top starts below the name, on white. Any other fills the page, with the name in white
on it. It's darkened only as much as the words need. Without a photo, the headline stands on white."""
import io
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, features

from . import arabic, extract
from .languages import LANGUAGES
from .feeds import get, named

W = 1404                   # the design's width; every measurement below is in these units
M = 96                     # side margin
RAQM = features.check("raqm")
# Scheherazade New has almost none of the presentation forms our own shaping draws with, so
# without libraqm (which needs FriBiDi on the system) Arabic cover headlines fall back to Amiri.
AR_HEAD = "ScheherazadeNew-Bold.ttf" if RAQM else "Amiri-Bold.ttf"
AR_NAME_H = 300            # the Arabic masthead's height in pixels, ink top to bottom
DAY_SIZE = 84              # the big day number in the nameplate
SMALL = 36                 # month and issue line
LIFT = 0.8                 # gamma for the photo: e-ink prints midtones darker than a screen
LIGHT, LIGHT_TOP = 170, 0.7  # white treatment when this share of the top fifth is at least this light
WHITE_FADE = 0.4           # how far down the photo the white fade reaches
READ = 115                 # the brightest 3% behind white type may be no lighter than this


class Page:
    """The screen the cover is for: its pixels, and its height in the design's units."""

    def __init__(self, cfg):
        self.w, self.h = cfg.screen_size
        self.s = self.w / W                    # pixels per design unit
        self.H = round(self.h / self.s)

    def blank(self, value) -> Image.Image:
        return Image.new("L", (self.w, self.h), value)


class Pen:
    """Draws on a page in the design's units."""

    def __init__(self, im, page):
        self.d, self.s, self.H = ImageDraw.Draw(im), page.s, page.H

    def textlength(self, text, **kw):
        return self.d.textlength(text, **kw) / self.s

    def textbbox(self, xy, text, **kw):
        return tuple(v / self.s for v in self.d.textbbox((xy[0] * self.s, xy[1] * self.s), text, **kw))

    def text(self, xy, text, **kw):
        self.d.text((xy[0] * self.s, xy[1] * self.s), text, **kw)


def _font(cfg, name, size):
    return ImageFont.truetype(str(cfg.assets_dir / "fonts" / name), size * cfg.screen_size[0] / W,
                              layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC)


def _len(d, text, font, ar=False):
    if ar and RAQM:
        return d.textlength(text, font=font, direction="rtl", language="ar")
    return d.textlength(arabic.visual(text) if ar else text, font=font)


def _text(d, xy, text, font, ar=False, fill=0):
    if ar and RAQM:
        d.text(xy, text, font=font, fill=fill, direction="rtl", language="ar")
    else:
        # Without libraqm/FriBiDi: shape and reorder ourselves.
        d.text(xy, arabic.visual(text) if ar else text, font=font, fill=fill)


def _wrap(d, text, font, width, max_lines, ar=False):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if _len(d, trial, font, ar) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and " ".join(lines) != " ".join(words):
        lines[-1] = lines[-1].rstrip(",.;:،") + "…"
    return lines


def _photo(story, box_w, box_h):
    """The cover photo at full resolution when the original (the feed's, else the article page's)
    can be fetched again, else the article's prepared picture. Grayscale, cropped to the box keeping the upper part (faces)."""
    im = None
    # The feed's photo first, then the article page's own (feeds often carry only small sizes).
    for url in dict.fromkeys(u for u in (getattr(story, "image_url", ""), getattr(story, "page_image", "")) if u):
        try:
            data, _ = get(url, timeout=20, **named(getattr(story, "source", None)))
            im = Image.open(io.BytesIO(data))
            im.load()
            if im.width >= 600:
                break
        except Exception:
            pass
        im = None
    if im is None and story.image:
        im = Image.open(io.BytesIO(story.image))
    if im is None:
        return None
    im = ImageOps.exif_transpose(im).convert("L")
    im = ImageOps.autocontrast(im, cutoff=1)
    im = im.point(lambda v: round(255 * (v / 255) ** LIFT))
    ratio = box_h / box_w
    if im.height / im.width > ratio:          # too tall: keep the top third's worth
        h = int(im.width * ratio)
        top = max(0, int((im.height - h) * 0.3))
        im = im.crop((0, top, im.width, top + h))
    else:                                      # too wide: centre
        w = int(im.height / ratio)
        left = (im.width - w) // 2
        im = im.crop((left, 0, left + w, im.height))
    return im.resize((box_w, box_h), Image.LANCZOS)


def _date_parts(cfg, ed):
    """The nameplate's date: a big part and a small-caps part (16 · DECEMBER)."""
    tz = ZoneInfo(cfg.timezone)
    day = ed.date.astimezone(tz)
    if cfg.cover_date == "month":
        return f"{day:%b}", f"{day:%Y}"
    return f"{day.day}", f"{day:%B}".upper()


def _issue_line(ed):
    return LANGUAGES["en"].issue.format(ed.number)


def _cover_story(ed):
    lead = ed.lead or (ed.articles[0] if ed.articles else None)
    if lead and not lead.image:
        lead = next((s for s in ed.articles if s.image and s.section == lead.section), lead)
    if not lead and ed.briefs:             # an issue of headlines only
        lead = next((s for s in ed.briefs if s.image_url), ed.briefs[0])
    return lead


def masthead(cfg, ed) -> str:
    """The name on the cover: the paper's own, or its second name when the cover story is in its
    second language."""
    story = _cover_story(ed)
    other = cfg.alt_name.strip()
    if not story or not other or story.lang == cfg.language or story.lang != cfg.second_language:
        return cfg.name
    if extract.detect_lang(other) == "ar" and not RAQM:
        return cfg.name                    # the Ruqaa masthead needs libraqm
    return other


def _masthead_font(d, cfg, name):
    """230, or as large as fits for a longer name."""
    ar = extract.detect_lang(name) == "ar"
    file, size = "Amiri-Bold.ttf" if ar else "Cardo-Bold.ttf", 230
    while size > 36 and _len(d, name, _font(cfg, file, size), ar) > W - 2 * M:
        size -= 2
    return _font(cfg, file, size), size, ar


def _nameplate(d, cfg, ed, fill):
    """Big day and small-caps month on the left, issue line on the right, masthead below.
    An Arabic name gets the Arabic nameplate instead.
    Returns the y where the masthead ends."""
    name = masthead(cfg, ed)
    if RAQM and extract.detect_lang(name) == "ar":
        return _nameplate_ar(d, cfg, ed, name, fill)
    big, small = _date_parts(cfg, ed)
    bf, sf = _font(cfg, "Cardo-Bold.ttf", DAY_SIZE), _font(cfg, "CrimsonText-SemiBold.ttf", SMALL)
    d.text((M, 14), big, font=bf, fill=fill)
    ys = 14 + DAY_SIZE - 4 - SMALL                       # small caps sit on the numeral's baseline
    d.text((M + d.textlength(big, font=bf) + 18, ys), small, font=sf, fill=fill)
    issue = _issue_line(ed)
    d.text((W - M - d.textlength(issue, font=sf), ys), issue, font=sf, fill=fill)
    rule = 14 + int(DAY_SIZE * 1.2)
    mf, msize, ar = _masthead_font(d, cfg, name)
    _text(d, ((W - _len(d, name, mf, ar)) / 2, rule + 6), name, mf, ar, fill)
    return rule + 6 + int(msize * 1.22)


def _nameplate_ar(d, cfg, ed, name, fill):
    """Arabic nameplate, read from the right: big day and month on the right, issue on the
    left (Scheherazade New), then the name in Aref Ruqaa, centred."""
    day = ed.date.astimezone(ZoneInfo(cfg.timezone))
    bf = _font(cfg, "ScheherazadeNew-Bold.ttf", DAY_SIZE + 6)
    sf = _font(cfg, "ScheherazadeNew-Bold.ttf", SMALL + 8)
    base = 14 + DAY_SIZE                                  # shared baseline of the date line
    ar = LANGUAGES["ar"]
    big, small = str(day.day), ar.months[day.month - 1]
    if cfg.cover_date == "month":
        big, small = small, str(day.year)
    big, small = ar.number(big), ar.number(small)
    kw = dict(direction="rtl", language="ar")
    d.text((W - M, base), big, font=bf, fill=fill, anchor="rs", **kw)
    month_x = W - M - d.textlength(big, font=bf, **kw) - 18
    d.text((month_x, base), small, font=sf, fill=fill, anchor="rs", **kw)
    d.text((M, base), ar.issue.format(ar.number(ed.number)), font=sf, fill=fill, anchor="ls", **kw)
    size = 400                                            # largest Ruqaa that fits width and height
    while True:
        mf = _font(cfg, "ArefRuqaa-Regular.ttf", size)
        bb = d.textbbox((0, 0), name, font=mf, **kw)
        if (bb[2] - bb[0] <= W - 2 * M and bb[3] - bb[1] <= AR_NAME_H) or size <= 36:
            break
        size -= 4
    top = 14 + int(DAY_SIZE * 1.2) + 24                   # top of the masthead's ink
    x = (W - (bb[2] - bb[0])) / 2 - bb[0]
    d.text((x, top - bb[1]), name, font=mf, fill=fill, **kw)
    return top + (bb[3] - bb[1]) + 30


def _balanced(d, text, font, width, ar):
    """The fewest lines that fit, then as even as possible (no lone last word)."""
    lines = _wrap(d, text, font, width, 9, ar)
    n, best = len(lines), lines
    w = width - 20
    while w > 0.78 * width:
        trial = _wrap(d, text, font, w, 9, ar)
        if len(trial) > n:
            break
        best, w = trial, w - 20
    return best


def _foot_headline(d, cfg, story, fill):
    """The lead headline set from the foot up: at most three lines, shrinking to fit.
    Returns the y of its first line."""
    bottom = d.H - 90
    ar = story.lang == "ar"
    name = AR_HEAD if ar else "CrimsonText-Bold.ttf"
    size = 90
    while True:
        font = _font(cfg, name, size)
        lines = _wrap(d, story.title, font, W - 2 * M, 4, ar)
        if len(lines) <= 2 or size <= 70:
            break
        size -= 4
    lines = _balanced(d, story.title, font, W - 2 * M, ar)[:3]
    lead = int(size * (1.32 if ar else 1.1))
    y = top = bottom - lead * len(lines)
    for line in lines:
        x = W - M - _len(d, line, font, ar) if ar else M
        _text(d, (x, y), line, font, ar, fill)
        y += lead
    return top


def _ramp(pg, fn) -> Image.Image:
    """A full-page mask from a function of y (0..1 → opacity 0..1)."""
    col = Image.new("L", (1, pg.h))
    col.putdata([max(0, min(255, round(255 * fn(y / pg.s)))) for y in range(pg.h)])
    return col.resize((pg.w, pg.h))


def _p97(im, mask) -> int:
    """The brightest-3% level of im under mask."""
    hist = im.histogram(mask)
    total, acc = sum(hist), 0
    for level, n in enumerate(hist):
        acc += n
        if total and acc >= 0.97 * total:
            return level
    return 0


def _light_top(photo) -> float:
    """Share of the photo's top fifth that is light grey or brighter (textured or not)."""
    band = photo.crop((0, 0, photo.width, photo.height // 5))
    hist = band.histogram()
    return sum(hist[LIGHT:]) / max(1, band.width * band.height)


def _shade(pg, photo, masks, curves, limit=20):
    """Darken photo by the given curves, stepping each up until the type over it reads.
    curves: functions step -> (y -> opacity); masks: where the type sits, one per curve."""
    steps = [0] * len(curves)
    q = 4                                              # search at quarter size; apply at full size
    small = photo.resize((pg.w // q, pg.h // q))
    sblack = Image.new("L", small.size, 0)
    for i, (mask, curve) in enumerate(zip(masks, curves)):
        smask = mask.resize(small.size)
        while steps[i] < limit:
            c = curve(steps[i])
            col = Image.new("L", (1, small.height))
            col.putdata([round(255 * c(y * q / pg.s)) for y in range(small.height)])
            if _p97(Image.composite(sblack, small, col.resize(small.size)), smask) <= READ:
                break
            steps[i] += 1
    combined = _ramp(pg, lambda y: max(c(s)(y) for c, s in zip(curves, steps)))
    return Image.composite(pg.blank(0), photo, combined), steps


def _type_mask(pg, draw_fn) -> Image.Image:
    """Where the type sits, widened by ~20 px, at quarter size (what _shade measures at)."""
    m = pg.blank(0)
    draw_fn(Pen(m, pg))
    return m.resize((pg.w // 4, pg.h // 4), Image.BOX).point(lambda v: 255 if v else 0).filter(ImageFilter.MaxFilter(11))


def _bottom_curve(top, height):
    """The headline fade, as a function of the step: starts higher and gets deeper."""
    def at(step):
        start = 0.62 - 0.012 * step
        depth = min(0.8 + 0.008 * step, 0.95)
        return lambda y: depth * min(1, max(0, ((y - top) / height - start) / (1 - start))) ** 1.4
    return at


def make(cfg, ed) -> bytes:
    pg = Page(cfg)
    H = pg.H
    im = pg.blank(255)
    d = Pen(im, pg)
    story = _cover_story(ed)
    def headline(dd, fill):
        _foot_headline(dd, cfg, story, fill)

    pic = _photo(story, pg.w, pg.h) if story else None
    if pic is not None and _light_top(pic) >= LIGHT_TOP:
        # White: the nameplate on paper, the photo below it fading up into the white.
        top = _nameplate(d, cfg, ed, 0) + 30
        ph = H - top
        cut = round(top * pg.s)
        photo = _photo(story, pg.w, pg.h - cut)
        page = pg.blank(255)
        page.paste(photo, (0, cut))
        white = pg.blank(255)
        page = Image.composite(white, page, _ramp(pg,
            lambda y: 1 if y < top else max(0, 1 - (y - top) / (ph * WHITE_FADE)) ** 1.6))
        page, _ = _shade(pg, page, [_type_mask(pg, lambda dd: headline(dd, 255))], [_bottom_curve(top, ph)])
        page.paste(im.crop((0, 0, pg.w, cut)), (0, 0))      # the nameplate, untouched
        im = page
        d = Pen(im, pg)
        headline(d, 255)
    elif pic is not None:
        # Dark: the photo fills the page, white nameplate and headline over adaptive gradients.
        def top_curve(step):
            depth = min(0.35 + 0.03 * step, 0.9)
            return lambda y: depth * max(0, 1 - y / 520) ** 1.2
        masks = [_type_mask(pg, lambda dd: _nameplate(dd, cfg, ed, 255)),
                 _type_mask(pg, lambda dd: headline(dd, 255))]
        im, _ = _shade(pg, pic, masks, [top_curve, _bottom_curve(0, H)])
        d = Pen(im, pg)
        _nameplate(d, cfg, ed, 255)
        headline(d, 255)
    elif story:
        # No story in the issue has a photo: the lead headline alone, large, on white.
        top = _nameplate(d, cfg, ed, 0)
        ar = story.lang == "ar"
        name = AR_HEAD if ar else "CrimsonText-Bold.ttf"
        size = 150 if ar else 140
        while True:
            font = _font(cfg, name, size)
            lines = _balanced(d, story.title, font, W - 2 * M, ar)
            lead = int(size * (1.32 if ar else 1.1))
            if lead * len(lines) <= H - top - 220 or size <= 80:
                break
            size -= 6
        y = top + (H - top - lead * len(lines)) // 2 - 20     # centred in the space under the nameplate
        for line in lines:
            x = W - M - _len(d, line, font, ar) if ar else M
            _text(d, (x, y), line, font, ar)
            y += lead
    else:
        _nameplate(d, cfg, ed, 0)

    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    return out.getvalue()
