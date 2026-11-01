"""Builds ``assets/player_card_bg.png`` from the reference card image.

The reference (``assets/player_card_reference.jpg``) has one song baked in.
This removes everything that changes per song - artwork square, title, artist,
both times, progress track and knob - and keeps what never changes (the glass
itself, waveform icon, control ring and the pause / rewind / forward icons).
``Astraea/utils/playercard.py`` then draws each song's details on top.

How the removal works: the old glyph / track pixels are found as the residue of
a large grayscale opening (bright shapes) or closing (dark knob), then filled
from their immediate surroundings.  Near the title the fill never crosses the
curved edge of the light glass lobe, so that edge stays sharp.

    python scripts/make_player_bg.py [reference.jpg] [out.png]
"""

import sys

import cv2
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else "assets/player_card_reference.jpg"
OUT = sys.argv[2] if len(sys.argv) > 2 else "assets/player_card_bg.png"

img = cv2.imread(SRC)
h, w = img.shape[:2]
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))
opened = cv2.morphologyEx(gray, cv2.MORPH_OPEN, K).astype(np.int16)
closed = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, K).astype(np.int16)
bright = gray.astype(np.int16) - opened          # thin bright things
dark = closed - gray.astype(np.int16)            # thin dark things
# the progress strip only holds 5 px lines, so a small kernel suffices and
# leaves the light/dark glass boundaries that cross it untouched
K9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
bright9 = gray.astype(np.int16) - cv2.morphologyEx(gray, cv2.MORPH_OPEN, K9).astype(np.int16)
dark9 = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, K9).astype(np.int16) - gray.astype(np.int16)

# --- edge of the light glass lobe (circle-like arc) near the title ------------
gs = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 1.5)
gx = np.abs(np.gradient(gs, axis=1))
rows = np.array(list(range(18, 37, 2)) + list(range(120, 142, 2)))
cols = np.array([175 + int(np.argmax(gx[y, 175:300])) for y in rows])
coef = np.polyfit(rows, cols, 2)
yy, xx = np.mgrid[0:h, 0:w]
lobe_edge = np.polyval(coef, yy)
side = xx > lobe_edge                            # False = light lobe, True = rest
near_edge = np.abs(xx - lobe_edge) <= 2          # keep the glass rim itself

# --- what to remove ----------------------------------------------------------
mask = np.zeros((h, w), bool)
for x0, y0, x1, y1 in ((106, 38, 292, 80), (106, 82, 292, 120)):      # title, artist
    mask[y0:y1, x0:x1] |= (bright[y0:y1, x0:x1] > 5) & ~near_edge[y0:y1, x0:x1]
for x0, y0, x1, y1 in (
    (30, 170, 88, 195), (452, 170, 508, 195),                         # times
    (86, 172, 456, 191),                                              # track
    (160, 158, 212, 204),                                             # knob
):
    mask[y0:y1, x0:x1] |= (bright9[y0:y1, x0:x1] > 4) | (dark9[y0:y1, x0:x1] > 4)
mask = cv2.dilate(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
mask[34:121, :105] = False                    # artwork block handled below
art = np.zeros((h, w), bool)
art[34:121, 18:105] = True                       # old artwork square (new one is drawn over it)


def fill(image, hole, same_side=None, iters=1500):
    """Fill ``hole`` pixels with the average of their neighbours, iteratively.
    With ``same_side`` a pixel only listens to neighbours on its own side."""
    ys, xs = np.where(hole)
    y0, y1, x0, x1 = max(ys.min() - 2, 0), min(ys.max() + 3, h), max(xs.min() - 2, 0), min(xs.max() + 3, w)
    blk = image[y0:y1, x0:x1].astype(np.float32)
    hl = hole[y0:y1, x0:x1]
    sd = None if same_side is None else same_side[y0:y1, x0:x1]
    blk[hl] = blk[~hl].mean(axis=0)
    for _ in range(iters):
        acc = np.zeros_like(blk)
        cnt = np.zeros(blk.shape[:2] + (1,), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = np.roll(blk, (dy, dx), (0, 1))
            ok = np.ones(blk.shape[:2], bool) if sd is None else (np.roll(sd, (dy, dx), (0, 1)) == sd)
            acc += nb * ok[..., None]
            cnt += ok[..., None]
        blk[hl] = (acc / np.maximum(cnt, 1))[hl]
    image[y0:y1, x0:x1] = np.clip(blk, 0, 255).astype(np.uint8)


clean = img.copy()
fill(clean, art)
fill(clean, mask & (np.arange(h)[:, None] < 125), same_side=side)
rest = mask & (np.arange(h)[:, None] >= 125)
if rest.any():
    fill(clean, rest)
clean = cv2.resize(clean, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
cv2.imwrite(OUT, clean)
print("wrote", OUT, clean.shape[1], "x", clean.shape[0])
