"""Images as Pillow RGBA, SVGs included (rendered with resvg). Only reads files."""

from __future__ import annotations

import io
import re
import warnings
import xml.etree.ElementTree as ET

SVG_DPI = 96  # resvg-py's default of 0 makes sizes in mm, in, pt etc. zero ("invalid size")
MAX_SVG_SIDE = 4096  # never render an SVG larger than this on its long side
# CSS absolute units in px at 96 dpi; em and ex as the usual 16 px font
_UNITS = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96, "em": 16, "ex": 8}
_LENGTH = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-z]*)\s*$")


def is_svg(path: str) -> bool:
    return path.lower().endswith(".svg")


def _length(v: str | None) -> float | None:
    m = _LENGTH.match(v or "")
    if not m or m.group(2) not in _UNITS:
        return None  # missing, a percentage, or junk
    x = float(m.group(1)) * _UNITS[m.group(2)]
    return x if x > 0 else None


def svg_size(path: str) -> tuple[float, float] | None:
    """The size an SVG declares in px (width/height, else the viewBox), from its root element only.
    None when it declares neither: resvg then sizes it to its content."""
    try:
        for _, el in ET.iterparse(path, events=("start",)):
            a = el.attrib
            break
        else:
            return None
    except (ET.ParseError, OSError, UnicodeError):
        return None
    w, h = _length(a.get("width")), _length(a.get("height"))
    vb = [float(x) for x in re.split(r"[\s,]+", a.get("viewBox", "").strip()) if _LENGTH.match(x)]
    vw, vh = (vb[2], vb[3]) if len(vb) == 4 and vb[2] > 0 and vb[3] > 0 else (None, None)
    if w and h:
        return w, h
    if vw and vh:  # one side given keeps the viewBox's aspect
        if w:
            return w, w * vh / vw
        if h:
            return h * vw / vh, h
        return vw, vh
    return None


def render_svg(path: str, fit: int | None = None, upscale: bool = False):
    """An SVG as an RGBA image: at its own size, or scaled to fit fit×fit (down always, up only with
    `upscale`; vectors stay sharp either way). Never larger than MAX_SVG_SIDE."""
    return render_svg_sized(path, fit, upscale)[0]


def render_svg_sized(path: str, fit: int | None = None, upscale: bool = False):
    """render_svg, plus the SVG's own size in px: (image, (w, h))."""
    size = svg_size(path)
    target = min(fit or MAX_SVG_SIDE, MAX_SVG_SIDE)
    if not size:  # sized by its content: render once at 1x to learn the size
        im = _render(path, 1.0)
        size = im.size
        if not _rescale(size, target, fit, upscale):
            return im, size
    zoom = target / max(size) if _rescale(size, target, fit, upscale) else 1.0
    return _render(path, zoom), size


def _rescale(size, target, fit, upscale) -> bool:
    long = max(size)
    return long > target or bool(upscale and fit and long < fit)


def _render(path: str, zoom: float):
    import resvg_py
    from PIL import Image

    png = resvg_py.svg_to_bytes(svg_path=path, zoom=zoom, dpi=SVG_DPI)
    with Image.open(io.BytesIO(png)) as im:
        return im.convert("RGBA")


def open_rgba(path: str, fit: int | None = None, upscale: bool = False):
    """The first frame of an image as RGBA. `fit` and `upscale` apply to SVGs only (rendered at that
    size); raster images come back at their own size for the caller to scale."""
    if is_svg(path):
        return render_svg(path, fit, upscale)
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with Image.open(path) as im:
            im.seek(0)
            return im.convert("RGBA")
