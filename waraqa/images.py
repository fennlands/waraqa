"""Downloads pictures and prepares them for a black-and-white screen."""
import io

from PIL import Image, ImageOps

from .feeds import get


def limits(cfg) -> tuple[int, int]:
    """The largest photo worth printing in an article on this screen."""
    scale = min(1.4, max(0.7, cfg.screen_size[0] / 1404))
    return round(1000 * scale), round(760 * scale)


def prepare(url: str, max_w: int = 1000, max_h: int = 760, **named) -> bytes | None:
    if not url or not url.startswith(("http://", "https://", "file://")):
        return None
    try:
        data, _ = get(url, timeout=20, **named)
    except Exception:
        return None
    return prepare_bytes(data, max_w, max_h)


def prepare_bytes(data: bytes, max_w: int = 1000, max_h: int = 760) -> bytes | None:
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    if im.width < 300 or im.height < 160:
        return None
    im = ImageOps.exif_transpose(im).convert("L")
    im = ImageOps.autocontrast(im, cutoff=1)
    im = _crop(im, 0.5)               # never taller than 2:1, so the heading fits on the first page
    im.thumbnail((max_w, max_h), Image.LANCZOS)
    return _jpeg(im)


def _crop(im, ratio):
    """Centre-crop so that height <= width * ratio (keeps the top third, where faces usually are)."""
    h = int(im.width * ratio)
    if im.height > h:
        top = int((im.height - h) * 0.35)
        im = im.crop((0, top, im.width, top + h))
    return im


def _jpeg(im):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=72, optimize=True, progressive=False)
    return out.getvalue()
