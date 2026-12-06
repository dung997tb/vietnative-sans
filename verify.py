#!/usr/bin/env python3
"""
Verify VietNativeSans-Bold.ttf:
  1. the TTF loads in fontTools;
  2. cmap covers the full required Vietnamese set with 0 missing
     (Ơ ơ Ư ư Đ đ and the whole U+1EA0..U+1EF9 block);
  3. a sample string renders with real ink for every character and no
     character falls back to the .notdef box.
Writes sample.png next to this script.
"""

import os
import sys

from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
TTF = os.path.join(HERE, "VietNativeSans-Bold.ttf")
SAMPLE = "TIẾNG VIỆT ĐÃ THẮNG RỒI ƯỚI Ệ"

REQUIRED = (
    [0x01A0, 0x01A1, 0x01AF, 0x01B0, 0x0110, 0x0111]          # Ơ ơ Ư ư Đ đ
    + list(range(0x1EA0, 0x1EFA))                              # U+1EA0..U+1EF9, the Vietnamese block
                                                               # (U+1EFA..U+1EFF are Welsh letters, not Vietnamese)
    + [ord(c) for c in
       "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"]
)


def main():
    font = TTFont(TTF)
    cmap = font.getBestCmap()
    print("loaded %s: %d glyphs, upm=%d, family=%s" % (
        os.path.basename(TTF), font["glyf"].__len__() if "glyf" in font else -1,
        font["head"].unitsPerEm,
        font["name"].getDebugName(1)))

    missing = [cp for cp in REQUIRED if cp not in cmap]
    print("required set: %d codepoints, missing: %d" % (len(REQUIRED), len(missing)))
    if missing:
        print("MISSING:", " ".join("U+%04X" % cp for cp in missing))
        return 1

    # -- render check with PIL -------------------------------------------
    from PIL import Image, ImageDraw, ImageFont

    size = 110
    face = ImageFont.truetype(TTF, size)

    def render(text):
        w = int(face.getlength(text)) + 40
        img = Image.new("L", (max(w, 200), 240), 0)
        ImageDraw.Draw(img).text((15, 45), text, font=face, fill=255)
        return img

    def ink(img):
        return sum(1 for px in img.getdata() if px > 0)

    def render_fixed(text):
        img = Image.new("L", (300, 240), 0)
        ImageDraw.Draw(img).text((15, 45), text, font=face, fill=255)
        return img

    notdef_img = render_fixed("\U0010FFFF").tobytes()   # unmapped -> .notdef box
    bad = []
    for ch in SAMPLE:
        if ch == " ":
            continue
        img = render_fixed(ch)
        if ink(img) < 200 or img.tobytes() == notdef_img:
            bad.append(ch)
    print("per-character render: %d chars checked, %d blank/tofu"
          % (len([c for c in SAMPLE if c != " "]), len(bad)))
    if bad:
        print("BAD CHARS:", bad)
        return 1

    img = render(SAMPLE)
    total = ink(img)
    img.save(os.path.join(HERE, "sample.png"))
    print("sample %r: total ink=%d px, saved sample.png" % (SAMPLE, total))
    if total < 5000:
        print("sample looks blank")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
