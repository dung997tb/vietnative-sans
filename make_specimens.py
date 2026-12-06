#!/usr/bin/env python3
"""
Render the specimen sheets (specimen-1 ... specimen-6) from the built font.

    python3 build_font.py && python3 make_specimens.py
"""

import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TTF = os.path.join(HERE, "VietNativeSans-Bold.ttf")
BG = (13, 13, 16)
FG = (255, 255, 255)

try:
    LAYOUT = ImageFont.Layout.RAQM
    ImageFont.truetype(TTF, 20, layout_engine=LAYOUT).getlength("AV")
except Exception:                       # no libraqm: plain layout, no kerning
    LAYOUT = ImageFont.Layout.BASIC


def sheet(name, lines, size=64, pitch=1.56, margin=44):
    """lines: list of strings, or (string, size) for a line at its own size."""
    rows = [(ln, size) if isinstance(ln, str) else ln for ln in lines]
    faces = {s: ImageFont.truetype(TTF, s, layout_engine=LAYOUT)
             for _, s in rows}
    width = int(max(faces[s].getlength(t) for t, s in rows)) + 2 * margin
    height = int(sum(s * pitch for _, s in rows)) + 2 * margin
    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)
    y = margin
    for text, s in rows:
        # baseline sits 0.95 em below the top of the row
        draw.text((margin, y + s * 0.34), text, font=faces[s], fill=FG)
        y += s * pitch
    img.save(os.path.join(HERE, name))
    print("wrote", name, img.size)


SHEETS = {
    "specimen-1-basic.png": [
        "ABCDEFGHIJKLM", "NOPQRSTUVWXYZ", "abcdefghijklm", "nopqrstuvwxyz",
        "0123456789", ".,;:!?'\"-()[]/%@#&*+=",
    ],
    "specimen-2-vowels1.png": [
        "Ă Â Đ Ê Ô Ơ Ư", "ă â đ ê ô ơ ư", "À Á Â Ã È É Ê Ì Í",
        "Ò Ó Ô Õ Ù Ú Ý", "à á â ã è é ê ì í", "ò ó ô õ ù ú ý",
        "Ă Â Ê Ô Ơ Ư Ă Â Ê Ô",
    ],
    "specimen-3-tones-upper.png": [
        "Ạ Ả Ấ Ầ Ẩ Ẫ Ậ", "Ắ Ằ Ẳ Ẵ Ặ", "Ẹ Ẻ Ẽ Ế Ề Ể Ễ Ệ",
        "Ị Ỉ Ọ Ỏ Ố Ồ Ổ Ỗ Ộ", "Ớ Ờ Ở Ỡ Ợ", "Ụ Ủ Ứ Ừ Ử Ữ Ự", "Ỳ Ỵ Ỷ Ỹ",
    ],
    "specimen-4-tones-lower.png": [
        "ạ ả ấ ầ ẩ ẫ ậ", "ắ ằ ẳ ẵ ặ", "ẹ ẻ ẽ ế ề ể ễ ệ",
        "ị ỉ ọ ỏ ố ồ ổ ỗ ộ", "ớ ờ ở ỡ ợ", "ụ ủ ứ ừ ử ữ ự", "ỳ ỵ ỷ ỹ đ",
    ],
    "specimen-5-words.png": [
        "TIẾNG VIỆT", "Đường về quê hương", "Người Việt Nam",
        "Cộng hòa xã hội", "Xin chào, cảm ơn bạn!", "Hôm nay trời đẹp quá",
    ],
    "specimen-6-fixed.png": [
        ("B G S s r 5 @ &", 150), ("SÔNG GÒN BẾP", 96), ("sông gòn bếp lửa", 96),
    ],
}

if __name__ == "__main__":
    for fname, lines in SHEETS.items():
        sheet(fname, lines)
