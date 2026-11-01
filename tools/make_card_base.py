"""Builds assets/player_card_base.png from assets/player_card_template.jpg.

The template shows a sample song.  This erases the sample title, artist,
thumbnail, times and progress knob (inpainting the glass behind them) so
Astraea can draw the real song on top at run time.  Needs opencv-python; the
bot itself does not (it ships the generated PNG).

    python tools/make_card_base.py
"""

import cv2
import numpy as np

SRC = "assets/player_card_template.jpg"
DST = "assets/player_card_base.png"

# erased completely (the new artwork is drawn over it): (x0, y0, x1, y1)
SOLID = [(17, 33, 104, 122)]                      # thumbnail
# only the thin strokes inside these boxes are erased, so the glass around
# the letters stays untouched
STROKES = [
    (107, 39, 242, 77),    # title
    (107, 81, 288, 118),   # artist
    (27, 165, 88, 196),    # elapsed time
    (436, 165, 505, 196),  # total time
    (84, 173, 440, 190),   # progress line
]
KNOB = (179, 181, 19)      # cx, cy, radius (whole ball erased)


def main():
    img = cv2.imread(SRC)
    mask = np.zeros(img.shape[:2], np.uint8)
    for x0, y0, x1, y1 in SOLID:
        mask[y0:y1, x0:x1] = 255
    # strokes = thin bright features (letters, the line); a morphological
    # opening removes exactly those and keeps the glass edges as they are
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    opened = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel)
    strokes = ((gray.astype(int) - opened.astype(int)) > 5).astype(np.uint8) * 255
    for x0, y0, x1, y1 in STROKES:
        mask[y0:y1, x0:x1] |= strokes[y0:y1, x0:x1]
    cv2.circle(mask, (KNOB[0], KNOB[1]), KNOB[2], 255, -1)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=2)
    out = cv2.inpaint(img, mask, 5, cv2.INPAINT_TELEA)
    cv2.imwrite(DST, out)
    print("wrote", DST, out.shape[1], "x", out.shape[0])


if __name__ == "__main__":
    main()
