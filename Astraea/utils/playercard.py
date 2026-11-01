#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.

"""Glass "now playing" card image (title, artist, artwork, progress, controls).

Pure Pillow, no bot imports, so it can be tested on its own.  Everything is
drawn at 2x and scaled down for smooth edges.
"""

import io
import os
import re

from PIL import (Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter,
                 ImageFont, ImageOps)

_LANCZOS = getattr(Image, "Resampling", Image).LANCZOS

W, H = 1080, 656          # final size (2x the reference image)
SS = 2                    # supersampling factor
MARGIN = 26               # card inset inside the image
RADIUS = 60               # card corner radius

_FONT_DIR = "assets"
WHITE = (255, 255, 255)
CARD_VERSION = "g2"          # bump when the look changes: invalidates cached cards
_BG_FILE = "player_card_bg.png"   # the liquid-glass image, per-song parts removed
_bg_cache = {}


def _asset_dirs():
    return (_FONT_DIR, os.path.join(os.path.dirname(__file__), "..", "..", "assets"))


def _asset_background():
    """The liquid-glass card background at SS scale (RGBA), or None."""
    if "bg" not in _bg_cache:
        bg = None
        for folder in _asset_dirs():
            path = os.path.join(folder, _BG_FILE)
            if os.path.isfile(path):
                try:
                    img = Image.open(path).convert("RGBA")
                    bg = img.resize((W * SS, H * SS), _LANCZOS)
                    break
                except Exception:
                    bg = None
        _bg_cache["bg"] = bg
    return _bg_cache["bg"]


def _font(name: str, size: int):
    for folder in _asset_dirs():
        try:
            return ImageFont.truetype(os.path.join(folder, name), size * SS)
        except OSError:
            continue
    return ImageFont.load_default()


def card_path(videoid) -> str:
    return f"cache/{videoid}_card_{CARD_VERSION}.png"


def fmt_time(seconds) -> str:
    seconds = max(0, int(seconds or 0))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_duration(text) -> int:
    """``"2:32"`` / ``"1:02:03"`` -> seconds (0 when unknown or live)."""
    try:
        total = 0
        for part in str(text).split(":"):
            total = total * 60 + int(part)
        return total
    except (TypeError, ValueError):
        return 0


def clean_artist(name) -> str:
    name = re.sub(r"\s*-\s*topic\s*$", "", str(name or ""), flags=re.I).strip()
    return name or "Unknown artist"


def _clean(text, fallback) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text or fallback


def _width(draw, text, font) -> int:
    return int(draw.textlength(text, font=font))


def _fit(draw, text, font, max_w) -> str:
    """Shorten with an ellipsis so the text fits ``max_w`` (already in SS px)."""
    if _width(draw, text, font) <= max_w:
        return text
    while text and _width(draw, text.rstrip() + "…", font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def _cover(img, size):
    return ImageOps.fit(img, size, method=_LANCZOS, centering=(0.5, 0.5))


def _backdrop(art):
    """Soft colour field taken from the artwork (or a neutral gradient)."""
    size = (W * SS, H * SS)
    if art is None:
        base = Image.new("RGB", size, (24, 26, 36))
        d = ImageDraw.Draw(base)
        d.ellipse([W * SS * 0.05, H * SS * 0.0, W * SS * 0.6, H * SS * 0.8], fill=(86, 98, 140))
        d.ellipse([W * SS * 0.45, H * SS * 0.3, W * SS * 1.0, H * SS * 1.1], fill=(120, 70, 110))
        base = base.filter(ImageFilter.GaussianBlur(110 * SS))
    else:
        base = _cover(art.convert("RGB"), size)
        base = base.filter(ImageFilter.GaussianBlur(70 * SS))
        base = ImageEnhance.Color(base).enhance(1.35)
    return ImageEnhance.Brightness(base).enhance(0.62)


def _rounded_mask(box, radius):
    mask = Image.new("L", (W * SS, H * SS), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [v * SS for v in box], radius=radius * SS, fill=255
    )
    return mask


def _glass(card_bg):
    """Highlight sweep + dark pool, like the reference glass material."""
    size = card_bg.size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # bright sheen from the top-left
    d.ellipse([-W * SS * 0.25, -H * SS * 0.9, W * SS * 0.62, H * SS * 0.55],
              fill=(255, 255, 255, 120))
    # dark pool lower centre
    d.ellipse([W * SS * 0.18, H * SS * 0.38, W * SS * 0.92, H * SS * 1.25],
              fill=(0, 0, 0, 130))
    layer = layer.filter(ImageFilter.GaussianBlur(95 * SS))
    return Image.alpha_composite(card_bg.convert("RGBA"), layer)


def _icon_waveform(d, cx, cy):
    heights = [26, 54, 82, 46, 24]
    gap, bw = 20, 9
    x = cx - (len(heights) * bw + (len(heights) - 1) * (gap - bw)) / 2
    for h in heights:
        d.rounded_rectangle(
            [x * SS, (cy - h / 2) * SS, (x + bw) * SS, (cy + h / 2) * SS],
            radius=bw * SS / 2, fill=(255, 255, 255, 235))
        x += gap


def _icon_pause(d, cx, cy):
    for dx in (-17, 17):
        d.rounded_rectangle(
            [(cx + dx - 9) * SS, (cy - 30) * SS, (cx + dx + 9) * SS, (cy + 30) * SS],
            radius=6 * SS, fill=(255, 255, 255, 245))


def _icon_skip(d, cx, cy, direction):
    """Double triangle; direction -1 = rewind, +1 = forward."""
    h, w = 22, 28
    for off in (-w / 2 - 2, w / 2 + 2):
        x = cx + off
        pts = [(x + direction * w / 2, cy), (x - direction * w / 2, cy - h),
               (x - direction * w / 2, cy + h)]
        d.polygon([(px * SS, py * SS) for px, py in pts], fill=(255, 255, 255, 245))


def render_card(title, artist, art_bytes=None, duration=0, elapsed=0) -> bytes:
    """PNG bytes of the player card.

    ``art_bytes``: cover image (any Pillow format) or ``None``.
    ``duration`` / ``elapsed``: seconds; ``duration`` 0 = unknown (empty bar).
    """
    title = _clean(title, "Unknown title")
    artist = clean_artist(artist)
    try:
        art = Image.open(io.BytesIO(art_bytes)) if art_bytes else None
        if art is not None:
            art.load()
            if art.size == (480, 360):  # hqdefault: black bars top and bottom
                art = art.crop((0, 45, 480, 315))
    except Exception:
        art = None

    size = (W * SS, H * SS)
    base = _asset_background()
    if base is not None:
        return _render_on_asset(base, title, artist, art, duration, elapsed)

    bg = _backdrop(art)
    # outer frame: darker, blurred copy so the card edge reads as glass
    outer = ImageEnhance.Brightness(bg).enhance(0.45)
    card_box = (MARGIN, MARGIN, W - MARGIN, H - MARGIN)
    card_mask = _rounded_mask(card_box, RADIUS)
    card = _glass(bg)
    canvas = Image.composite(card, outer.convert("RGBA"), card_mask)

    # glass rim
    rim = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        [v * SS for v in card_box], radius=RADIUS * SS,
        outline=(255, 255, 255, 105), width=3 * SS)
    canvas = Image.alpha_composite(canvas, rim)

    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # artwork (rounded square) with a soft shadow
    ax, ay, asz = 76, 78, 190
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [ax * SS, (ay + 10) * SS, (ax + asz) * SS, (ay + asz + 10) * SS],
        radius=34 * SS, fill=(0, 0, 0, 120))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(14 * SS)))
    if art is not None:
        square = _cover(art.convert("RGB"), (asz * SS, asz * SS)).convert("RGBA")
    else:
        square = Image.new("RGBA", (asz * SS, asz * SS), (60, 66, 90, 255))
        ImageDraw.Draw(square).ellipse(
            [asz * SS * 0.3, asz * SS * 0.25, asz * SS * 0.7, asz * SS * 0.65],
            fill=(255, 255, 255, 120))
    m = Image.new("L", square.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, *square.size], radius=34 * SS, fill=255)
    layer.paste(square, (ax * SS, ay * SS), m)

    # title / artist
    f_title, f_artist = _font("Inter-SemiBold.otf", 62), _font("Inter-Medium.otf", 56)
    tx, max_w = 306, (930 - 306) * SS
    d.text((tx * SS, 86 * SS), _fit(d, title, f_title, max_w), font=f_title,
           fill=(255, 255, 255, 250))
    d.text((tx * SS, 172 * SS), _fit(d, artist, f_artist, max_w), font=f_artist,
           fill=(255, 255, 255, 175))
    _icon_waveform(d, 985, 132)

    # progress
    total = max(0, int(duration or 0))
    done = min(max(0, int(elapsed or 0)), total) if total else 0
    f_time = _font("Inter-Medium.otf", 36)
    left, right = fmt_time(done), (fmt_time(total) if total else "--:--")
    ty = 372
    d.text((76 * SS, ty * SS), left, font=f_time, fill=(255, 255, 255, 215))
    rw = _width(d, right, f_time)
    d.text((1004 * SS - rw, ty * SS), right, font=f_time, fill=(255, 255, 255, 215))
    x0 = 76 + _width(d, left, f_time) / SS + 30
    x1 = 1004 - rw / SS - 30
    x0 = max(x0, 76 + _width(d, "00:00", f_time) / SS + 30)
    cy = ty + 26
    d.rounded_rectangle([x0 * SS, (cy - 5) * SS, x1 * SS, (cy + 5) * SS],
                        radius=5 * SS, fill=(255, 255, 255, 85))
    frac = (done / total) if total else 0
    kx = x0 + (x1 - x0) * frac
    if frac:
        d.rounded_rectangle([x0 * SS, (cy - 5) * SS, kx * SS, (cy + 5) * SS],
                            radius=5 * SS, fill=(255, 255, 255, 235))
    d.ellipse([(kx - 17) * SS, (cy - 17) * SS, (kx + 17) * SS, (cy + 17) * SS],
              fill=(255, 255, 255, 255), outline=(0, 0, 0, 60), width=2 * SS)

    # controls
    ccx, ccy = W / 2, 520
    d.ellipse([(ccx - 84) * SS, (ccy - 84) * SS, (ccx + 84) * SS, (ccy + 84) * SS],
              fill=(255, 255, 255, 30), outline=(255, 255, 255, 170), width=3 * SS)
    _icon_pause(d, ccx, ccy)
    _icon_skip(d, ccx - 245, ccy, -1)
    _icon_skip(d, ccx + 245, ccy, +1)

    canvas = Image.alpha_composite(canvas, layer)
    out = canvas.convert("RGB").resize((W, H), _LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _shadowed_text(canvas, xy, text, font, fill, anchor="ls", blur=7, alpha=120):
    """Text with a soft dark halo so it stays readable on bright glass."""
    halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).text(xy, text, font=font, fill=(0, 0, 0, alpha), anchor=anchor)
    canvas = Image.alpha_composite(canvas, halo.filter(ImageFilter.GaussianBlur(blur * SS / 2)))
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, text, font=font, fill=fill, anchor=anchor)
    return Image.alpha_composite(canvas, layer)


def _render_on_asset(base, title, artist, art, duration, elapsed):
    """Draw this song's details on the liquid-glass background.

    The background already holds everything that never changes (glass, waveform
    icon, control ring, pause / rewind / forward).  Positions are the ones of
    the reference image, doubled.
    """
    canvas = base.copy()
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))

    # artwork: rounded square with a soft shadow
    ax, ay, asz = 43, 74, 158
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [ax * SS, (ay + 8) * SS, (ax + asz) * SS, (ay + asz + 8) * SS],
        radius=20 * SS, fill=(0, 0, 0, 110))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(9 * SS)))
    if art is not None:
        square = _cover(art.convert("RGB"), (asz * SS, asz * SS)).convert("RGBA")
    else:
        square = Image.new("RGBA", (asz * SS, asz * SS), (58, 62, 78, 255))
        ImageDraw.Draw(square).ellipse(
            [asz * SS * 0.3, asz * SS * 0.25, asz * SS * 0.7, asz * SS * 0.65],
            fill=(255, 255, 255, 110))
    mask = Image.new("L", square.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, *square.size], radius=20 * SS, fill=255)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(square, (ax * SS, ay * SS), mask)
    canvas = Image.alpha_composite(canvas, layer)

    # title and artist
    f_title, f_artist = _font("Inter-SemiBold.otf", 52), _font("Inter-Medium.otf", 52)
    tx, max_w = 227, (936 - 227) * SS
    canvas = _shadowed_text(canvas, (tx * SS, 134 * SS), _fit(probe, title, f_title, max_w),
                            f_title, (255, 255, 255, 245), alpha=60)
    canvas = _shadowed_text(canvas, (tx * SS, 219 * SS), _fit(probe, artist, f_artist, max_w),
                            f_artist, (255, 255, 255, 200), alpha=60)

    # progress: times left/right, track in between, knob
    total = max(0, int(duration or 0))
    done = min(max(0, int(elapsed or 0)), total) if total else 0
    f_time = _font("Inter-Medium.otf", 36)
    left, right = fmt_time(done), (fmt_time(total) if total else "--:--")
    lw, rw = _width(probe, left, f_time), _width(probe, right, f_time)
    base_y = 377
    canvas = _shadowed_text(canvas, (72 * SS, base_y * SS), left, f_time,
                            (255, 255, 255, 220), blur=5, alpha=50)
    canvas = _shadowed_text(canvas, (1002 * SS - rw, base_y * SS), right, f_time,
                            (255, 255, 255, 220), blur=5, alpha=50)
    x0 = max(184, 72 + lw / SS + 26)
    x1 = min(896, 1002 - rw / SS - 26)
    cy = 362
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0 * SS, (cy - 5) * SS, x1 * SS, (cy + 5) * SS],
                        radius=5 * SS, fill=(255, 255, 255, 80))
    frac = (done / total) if total else 0
    # the knob travels between the labels without ever touching them
    kx = (x0 + 12) + ((x1 - 12) - (x0 + 12)) * frac
    if frac:
        d.rounded_rectangle([x0 * SS, (cy - 5) * SS, kx * SS, (cy + 5) * SS],
                            radius=5 * SS, fill=(255, 255, 255, 240))
    r = 25
    d.ellipse([(kx - r) * SS, (cy - r) * SS, (kx + r) * SS, (cy + r) * SS],
              fill=(52, 52, 55, 235), outline=(255, 255, 255, 150), width=2 * SS)
    d.arc([(kx - r + 5) * SS, (cy - r + 5) * SS, (kx + r - 5) * SS, (cy + r - 5) * SS],
          start=200, end=300, fill=(255, 255, 255, 70), width=2 * SS)
    canvas = Image.alpha_composite(canvas, layer)

    out = canvas.convert("RGB").resize((W, H), _LANCZOS)
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    return buf.getvalue()
