#!/usr/bin/env python3
"""
VietNative Sans -- an original bold condensed geometric sans, drawn entirely
from code.

Every glyph in this font is computed here, in this file, from numbers: stems
and bars are rectangles, bowls are ellipses with a counter subtracted, and
the letters that need a real spine (S, s, 2, 3, 5, 6, 9, &, @, ?) are drawn
with a variable-width stroke swept along a small Bezier skeleton.  No outline
from any existing font is used or copied.

Shapes are combined with real boolean operations (union / difference /
intersection), so the finished glyphs have clean, overlap-free outlines with
true quadratic curves -- they stay clean when a caption renderer adds an
outline stroke around the text.

Vietnamese support is compositional.  The diacritic marks (circumflex, breve,
horn, grave, acute, tilde, hook above, dot below) are drawn once; every
precomposed Vietnamese codepoint is then assembled from its Unicode NFD
decomposition (base letter + combining marks):

  * circumflex / breve hug the letter;
  * acute, grave and hook-above sit at the right shoulder of a circumflex
    (the traditional Vietnamese arrangement, which also keeps stacks low);
  * every other tone mark stacks above the shape mark;
  * the horn is welded onto the upper right of o / u;
  * the dot below goes under the letter.

Build:  python3 build_font.py   ->   VietNativeSans-Bold.ttf
Needs:  fontTools, skia-pathops
"""

import math
import unicodedata

from fontTools import agl
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from pathops import Path, PathOp
from pathops import op as _path_op
from pathops import simplify as _path_simplify

# --------------------------------------------------------------------------
# Font identity -- the working name lives here only, so renaming the font
# later is a one-line change.
# --------------------------------------------------------------------------
FONT_NAME = "VietNative Sans"
STYLE_NAME = "Bold"
VERSION = "1.000"

# --------------------------------------------------------------------------
# The grid.  Units per em = 1000, baseline at y=0, y grows upwards.
# --------------------------------------------------------------------------
UPM = 1000
CAP = 700          # cap height
XH = 500           # x-height
ASC = 730          # ascender (b, d, h, k, l stems)
DESC = -210        # descender depth (g, p, q, y tails)

# Condensing.  Letters are drawn on a wide grid and then squeezed
# horizontally: capitals to CAP_SX, everything else to LC_SX.  Stem weights
# below are given on the wide grid, so that after the squeeze a capital stem
# is ~119 units and a lowercase stem ~113.  Round dots, diagonals and swept
# strokes compensate for the squeeze (see disc / diag / stroke).
CAP_SX = 0.72
LC_SX = 0.80
_SX = 1.0          # the squeeze of the glyph being drawn right now

# Stroke weights.  Vertical strokes are heavier than horizontal ones and
# round strokes are a touch heavier than straight ones, so that everything
# *looks* the same weight.
T = 180            # capital stem (119 after the squeeze)
TR = 189           # capital round stroke at its widest
TH = 114           # capital horizontal stroke
LT = 155           # lowercase stem (113 after the squeeze)
LR = 161           # lowercase round stroke at its widest
LH = 106            # lowercase horizontal stroke
OS = 12            # overshoot of capital rounds past baseline / cap height
LOS = 10           # overshoot of lowercase rounds

K = 0.5523         # Bezier circle constant
KI = 0.575         # counters are drawn very slightly squarer


# --------------------------------------------------------------------------
# Shapes.  A Shape wraps a path; shapes are combined with | (union),
# - (difference) and & (intersection).
# --------------------------------------------------------------------------

class Shape:
    __slots__ = ("path",)

    def __init__(self, path=None):
        self.path = path if path is not None else Path()

    def _op(self, other, operator):
        return Shape(_path_op(self.path, other.path, operator,
                              fix_winding=True, keep_starting_points=False))

    def __or__(self, other):
        return self._op(other, PathOp.UNION)

    def __sub__(self, other):
        return self._op(other, PathOp.DIFFERENCE)

    def __and__(self, other):
        return self._op(other, PathOp.INTERSECTION)

    def transformed(self, a, b, c, d, e, f):
        out = Path()
        self.path.draw(TransformPen(out.getPen(), (a, b, c, d, e, f)))
        return Shape(_path_simplify(out, fix_winding=True,
                                    keep_starting_points=False))

    def moved(self, dx=0.0, dy=0.0):
        return self.transformed(1, 0, 0, 1, dx, dy)

    def scaled(self, sx, sy=None):
        return self.transformed(sx, 0, 0, sx if sy is None else sy, 0, 0)

    def flip_x(self, about):
        """Mirror left <-> right about the vertical line x = about."""
        return self.transformed(-1, 0, 0, 1, 2 * about, 0)

    def flip_y(self, about):
        return self.transformed(1, 0, 0, -1, 0, 2 * about)

    def turned(self, cx, cy):
        """Rotate by 180 degrees about (cx, cy)."""
        return self.transformed(-1, 0, 0, -1, 2 * cx, 2 * cy)

    def bbox(self):
        b = self.path.bounds
        return b if b else (0, 0, 0, 0)

    def empty(self):
        return not self.path.verbs


def union(*shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out | s
    return out


# -- primitives ---------------------------------------------------------------

def poly(pts):
    p = Path()
    pen = p.getPen()
    pen.moveTo(pts[0])
    for pt in pts[1:]:
        pen.lineTo(pt)
    pen.closePath()
    return Shape(p)


def rect(x0, y0, x1, y1):
    return poly([(x0, y0), (x0, y1), (x1, y1), (x1, y0)])


def ellipse(cx, cy, rx, ry, k=K):
    p = Path()
    pen = p.getPen()
    pen.moveTo((cx + rx, cy))
    pen.curveTo((cx + rx, cy + k * ry), (cx + k * rx, cy + ry), (cx, cy + ry))
    pen.curveTo((cx - k * rx, cy + ry), (cx - rx, cy + k * ry), (cx - rx, cy))
    pen.curveTo((cx - rx, cy - k * ry), (cx - k * rx, cy - ry), (cx, cy - ry))
    pen.curveTo((cx + k * rx, cy - ry), (cx + rx, cy - k * ry), (cx + rx, cy))
    pen.closePath()
    return Shape(p)


def disc(cx, cy, r):
    """A dot that is still round after the glyph has been squeezed."""
    return ellipse(cx, cy, r / _SX, r)


def ring(cx, cy, rx, ry, tv, th):
    """Elliptical ring: `tv` thick at the sides, `th` thick top and bottom."""
    return ellipse(cx, cy, rx, ry) - ellipse(cx, cy, rx - tv, ry - th, KI)


def dome(xl, xr, top, ry, base, k=K):
    """A shape with straight sides and an elliptical top (an arch outline)."""
    cx, rx, cy = (xl + xr) / 2.0, (xr - xl) / 2.0, top - ry
    p = Path()
    pen = p.getPen()
    pen.moveTo((xl, base))
    pen.lineTo((xl, cy))
    pen.curveTo((xl, cy + k * ry), (cx - k * rx, top), (cx, top))
    pen.curveTo((cx + k * rx, top), (xr, cy + k * ry), (xr, cy))
    pen.lineTo((xr, base))
    pen.closePath()
    return Shape(p)


def dshape(x0, y0, y1, x1, rx, k=K):
    """Flat on the left, elliptical on the right (outline of a B/D/P bowl)."""
    cy, ry, xs = (y0 + y1) / 2.0, (y1 - y0) / 2.0, x1 - rx
    p = Path()
    pen = p.getPen()
    pen.moveTo((x0, y0))
    pen.lineTo((x0, y1))
    pen.lineTo((xs, y1))
    pen.curveTo((xs + k * rx, y1), (x1, cy + k * ry), (x1, cy))
    pen.curveTo((x1, cy - k * ry), (xs + k * rx, y0), (xs, y0))
    pen.closePath()
    return Shape(p)


def bowl(x0, y0, y1, x1, rx, tv, th_bot, th_top, hole_x0):
    """The bowl of B / D / P / R: `tv` thick at the right, with horizontal
    arms th_bot / th_top thick.  The counter starts at hole_x0."""
    outer = dshape(x0, y0, y1, x1, rx)
    inner = dshape(hole_x0, y0 + th_bot, y1 - th_top, x1 - tv,
                   max(rx - tv, 20), KI)
    return outer - inner


def diag(p0, p1, w):
    """A straight stroke whose centre line runs p0 -> p1, `w` thick
    (measured across the stroke), with horizontal cuts at both ends."""
    (x0, y0), (x1, y1) = p0, p1
    ln = math.hypot((x1 - x0) * _SX, y1 - y0)
    h = w / 2.0 / (abs(y1 - y0) / ln) / _SX  # half width along the cut
    return poly([(x0 - h, y0), (x1 - h, y1), (x1 + h, y1), (x0 + h, y0)])


def wedge(cx, cy, a1, a2, r=4000):
    """A pie slice from angle a1 to a2 (degrees, counter-clockwise)."""
    n = max(2, int(abs(a2 - a1) / 30) + 1)
    pts = [(cx, cy)]
    for i in range(n + 1):
        a = math.radians(a1 + (a2 - a1) * i / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return poly(pts)


def halfplane(px, py, ang, r=4000):
    """Everything to the LEFT of the line through (px, py) heading `ang`."""
    a = math.radians(ang)
    dx, dy = math.cos(a), math.sin(a)
    nx, ny = -dy, dx
    return poly([(px - dx * r, py - dy * r), (px + dx * r, py + dy * r),
                 (px + dx * r + nx * r, py + dy * r + ny * r),
                 (px - dx * r + nx * r, py - dy * r + ny * r)])


def vee(x0, x1, ytop, ybot, wh, flat):
    """A V: outer corners (x0, ytop) / (x1, ytop), a flat vertex `flat` wide
    at ybot, strokes `wh` wide measured horizontally."""
    xm = (x0 + x1) / 2.0
    outer = poly([(x0, ytop), (xm - flat / 2.0, ybot),
                  (xm + flat / 2.0, ybot), (x1, ytop)])
    slope = (xm - flat / 2.0 - x0) / float(ytop - ybot)   # dx per unit down
    yv = ytop - (xm - (x0 + wh)) / slope
    inner = poly([(x0 + wh, ytop), (xm, yv), (x1 - wh, ytop)])
    return outer - inner


# -- the stroke tool ------------------------------------------------------------
#
# A skeleton is a list of nodes (x, y, heading in degrees, stroke width).
# Consecutive nodes are joined by a cubic Bezier that leaves and arrives
# along the given headings; between two axis-aligned headings the join is an
# exact quarter ellipse.  The stroke is the band of the given (smoothly
# interpolated) width around that skeleton, with flat ends.

def _unit(ang):
    a = math.radians(ang)
    return math.cos(a), math.sin(a)


def _segments(nodes):
    segs = []
    for n0, n1 in zip(nodes, nodes[1:]):
        x0, y0, a0, w0 = n0[:4]
        x1, y1, a1, w1 = n1[:4]
        t_out = n0[5] if len(n0) > 5 else 1.0
        t_in = n1[4] if len(n1) > 4 else 1.0
        d0, d1 = _unit(a0), _unit(a1)
        dx, dy = x1 - x0, y1 - y0
        chord = math.hypot(dx, dy)
        horiz0, vert0 = abs(d0[1]) < 1e-6, abs(d0[0]) < 1e-6
        horiz1, vert1 = abs(d1[1]) < 1e-6, abs(d1[0]) < 1e-6
        if horiz0 and vert1:
            h0, h1 = K * abs(dx), K * abs(dy)
        elif vert0 and horiz1:
            h0, h1 = K * abs(dy), K * abs(dx)
        else:
            dot = max(-1.0, min(1.0, d0[0] * d1[0] + d0[1] * d1[1]))
            th = math.acos(dot)
            if th > 1e-3:
                f = (4.0 / 3.0) * math.tan(th / 4.0) / (2.0 * math.sin(th / 2.0))
            else:
                f = 1.0 / 3.0
            h0 = h1 = chord * f
        h0 *= t_out
        h1 *= t_in
        segs.append(((x0, y0), (x0 + d0[0] * h0, y0 + d0[1] * h0),
                     (x1 - d1[0] * h1, y1 - d1[1] * h1), (x1, y1), w0, w1))
    return segs


def _bez(seg, t):
    p0, p1, p2, p3 = seg[:4]
    mt = 1.0 - t
    a, b, c, d = mt ** 3, 3 * mt * mt * t, 3 * mt * t * t, t ** 3
    x = a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0]
    y = a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]
    a, b, c = 3 * mt * mt, 6 * mt * t, 3 * t * t
    tx = a * (p1[0] - p0[0]) + b * (p2[0] - p1[0]) + c * (p3[0] - p2[0])
    ty = a * (p1[1] - p0[1]) + b * (p2[1] - p1[1]) + c * (p3[1] - p2[1])
    return x, y, tx, ty


def _offset(seg, t, side):
    x, y, tx, ty = _bez(seg, t)
    nx, ny = -ty, tx * _SX                  # normal, as it is after the squeeze
    ln = math.hypot(nx, ny) or 1.0
    s = t * t * (3 - 2 * t)
    w = seg[4] + (seg[5] - seg[4]) * s
    return x + nx / ln * w / 2.0 / _SX * side, y + ny / ln * w / 2.0 * side


def stroke(nodes, steps=8):
    segs = _segments(nodes)
    eps = 1e-4

    def side_pts(side):
        out = []          # (point, derivative wrt t, dt)
        for seg in segs:
            dt = 1.0 / steps
            for i in range(steps + 1):
                t = i * dt
                ta, tb = max(0.0, t - eps), min(1.0, t + eps)
                pa, pb = _offset(seg, ta, side), _offset(seg, tb, side)
                der = ((pb[0] - pa[0]) / (tb - ta), (pb[1] - pa[1]) / (tb - ta))
                out.append((_offset(seg, t, side), der, dt, i))
        return out

    def run(pen, pts, forward):
        seq = pts if forward else pts[::-1]
        sgn = 1.0 if forward else -1.0
        for (pa, da, dt, ia), (pb, db, _, ib) in zip(seq, seq[1:]):
            if (forward and ib == 0) or (not forward and ia == 0):
                continue      # the seam between two segments: same point
            pen.curveTo((pa[0] + sgn * da[0] * dt / 3, pa[1] + sgn * da[1] * dt / 3),
                        (pb[0] - sgn * db[0] * dt / 3, pb[1] - sgn * db[1] * dt / 3),
                        pb)

    left, right = side_pts(1.0), side_pts(-1.0)
    p = Path()
    pen = p.getPen()
    pen.moveTo(left[0][0])
    run(pen, left, True)
    pen.lineTo(right[-1][0])
    run(pen, right, False)
    pen.closePath()
    return Shape(_path_simplify(p, fix_winding=True, keep_starting_points=False))


def ribbon(centre, thick, x0, x1, n=14):
    """A wavy horizontal band: for x0 <= x <= x1 it runs from
    centre(x) - thick(x) / 2 up to centre(x) + thick(x) / 2, with vertical
    cuts at both ends.  (Used for the tildes.)"""
    eps = 1e-3
    dx = (x1 - x0) / float(n)

    def edge(sign):
        f = lambda x: centre(x) + sign * thick(x) / 2.0
        return [(x0 + i * dx, f(x0 + i * dx),
                 (f(x0 + i * dx + eps) - f(x0 + i * dx - eps)) / (2 * eps))
                for i in range(n + 1)]

    top, bot = edge(1.0), edge(-1.0)[::-1]
    p = Path()
    pen = p.getPen()
    pen.moveTo(top[0][:2])
    for (xa, ya, da), (xb, yb, db) in zip(top, top[1:]):
        pen.curveTo((xa + dx / 3, ya + da * dx / 3), (xb - dx / 3, yb - db * dx / 3), (xb, yb))
    pen.lineTo(bot[0][:2])
    for (xa, ya, da), (xb, yb, db) in zip(bot, bot[1:]):
        pen.curveTo((xa - dx / 3, ya - da * dx / 3), (xb + dx / 3, yb + db * dx / 3), (xb, yb))
    pen.closePath()
    return Shape(p)


def tilde_shape(half, mid, amp, thick):
    """A tilde `2 * half` wide centred on (0, mid): low at the left end,
    a hump, a valley, high at the right end; heaviest through the middle."""
    period = half / 1.42

    def centre(x):
        return mid - amp * math.sin(math.pi * x / period)

    def th(x):
        slope = -amp * math.pi / period * math.cos(math.pi * x / period)
        taper = 1.0 - 0.22 * (abs(x) / half) ** 2
        return thick * taper * math.sqrt(1.0 + 0.8 * slope * slope)

    return ribbon(centre, th, -half, half)


# --------------------------------------------------------------------------
# Diacritic marks.  Each mark is drawn once in local coordinates: centred on
# x = 0, sitting on y = 0 (the dot below hangs under y = 0).
# --------------------------------------------------------------------------

def _mark_acute():       # U+0301: a wedge, heavier at the top
    return poly([(-92, 0), (-22, 0), (110, 160), (-8, 160)])


def _mark_grave():       # U+0300
    return _mark_acute().flip_x(0)


def _mark_circumflex():  # U+0302: a chevron with flat feet
    return vee(-142, 142, 0, 132, 104, 50)


def _mark_breve():       # U+0306: a cup, thick at the bottom, thin tips
    outer = ellipse(0, 126, 132, 126)
    inner = ellipse(0, 126, 70, 58, KI)
    return (outer - inner) & rect(-200, 0, 200, 120)


def _mark_tilde():       # U+0303
    return tilde_shape(150, 58, 27, 54)


def _mark_hook():        # U+0309: hook above, a small question-mark curl
    return stroke([(-64, 118, 76, 68), (0, 148, 0, 68), (66, 108, 270, 74),
                   (8, 44, 222, 66), (0, 0, 262, 66)]) & rect(-200, 0, 200, 300)


def _mark_dotbelow():    # U+0323
    return disc(0, -66, 66)


def _mark_horn():        # U+031B: drawn from its root, which is buried
    p = Path()               # in the letter; it sweeps right, then up
    pen = p.getPen()
    pen.moveTo((-40, -48))
    pen.curveTo((100, -48), (170, 30), (176, 168))
    pen.lineTo((72, 160))
    pen.curveTo((70, 112), (40, 68), (-40, 60))
    pen.closePath()
    return Shape(p)


MARK_FUNCS = {
    "\u0300": _mark_grave,
    "\u0301": _mark_acute,
    "\u0302": _mark_circumflex,
    "\u0303": _mark_tilde,
    "\u0306": _mark_breve,
    "\u0309": _mark_hook,
    "\u031b": _mark_horn,
    "\u0323": _mark_dotbelow,
}
MARK_SX = 0.84     # the marks are squeezed too (the dot stays round)
MARK_SHAPES = {ch: (fn() if ch == "\u0323" else fn().scaled(MARK_SX, 1))
               for ch, fn in MARK_FUNCS.items()}
# The floating marks are drawn at the same weight as the stems, so a
# stacked Vietnamese letter reads as one letter (horn and dot-below keep
# their own geometry).
MARK_SHAPES = {ch: (s if ch in ("\u031b", "\u0323") else s.scaled(1.1, 1.1))
               for ch, s in MARK_SHAPES.items()}
# Capitals carry slightly flattened marks so that stacks stay compact.
CAP_MARK_SCALE = 0.90
MARK_SHAPES_CAP = {ch: (s if ch in "\u031b\u0323" else s.scaled(1.04, CAP_MARK_SCALE))
                   for ch, s in MARK_SHAPES.items()}

# Tone marks that sit beside a circumflex are drawn steeper and smaller, so
# that the pair reads as one tidy group.
SIDE_SHAPES = {
    "\u0301": poly([(-50, 0), (14, 0), (100, 130), (-8, 130)]).scaled(MARK_SX, 1),
    "\u0300": poly([(-50, 0), (14, 0), (100, 130), (-8, 130)]).flip_x(0).scaled(MARK_SX, 1),
    "\u0309": MARK_SHAPES["\u0309"].scaled(0.84),
}
SIDE_SHAPES_CAP = {ch: s.scaled(1.04, CAP_MARK_SCALE) for ch, s in SIDE_SHAPES.items()}

SHAPE_MARKS = {"\u0302", "\u0306"}
TONE_MARKS = {"\u0300", "\u0301", "\u0303", "\u0309"}
HORN = "\u031b"
DOT_BELOW = "\u0323"


# --------------------------------------------------------------------------
# Base letterforms.  Each entry: character -> (draw function, advance width).
# --------------------------------------------------------------------------

BASE = {}


def base(ch, width):
    def deco(fn):
        BASE[ch] = (fn, width)
        return fn
    return deco


SB = 62            # side bearing of a capital stem

# -- capitals ---------------------------------------------------------------

@base("A", 730)
def _A():
    a = vee(10, 720, 0, CAP, 166, 116)
    hull = poly([(10, 0), (307, CAP), (423, CAP), (720, 0)])
    return a | (rect(100, 150, 630, 250) & hull)


@base("B", 686)
def _B():
    stem = rect(SB, 0, SB + T, CAP)
    top = bowl(SB, 322, CAP, 612, 200, T, 98, TH, SB + T)
    bot = bowl(SB, 0, 420, 652, 216, TR, TH, 98, SB + T)
    return stem | top | bot


def _c_ring(cx, cy, rx, ry, tv, th, a_top, a_bot):
    return ring(cx, cy, rx, ry, tv, th) - wedge(cx, cy, a_bot, a_top)


@base("C", 672)
def _C():
    return _c_ring(366, 350, 328, 350 + OS, TR, TH, 40, -40)


@base("D", 722)
def _D():
    return rect(SB, 0, SB + T, CAP) | bowl(SB, 0, CAP, 686, 330, TR, TH, TH, SB + T)


@base("E", 632)
def _E():
    return union(rect(SB, 0, SB + T, CAP), rect(SB, CAP - TH, 590, CAP),
                 rect(SB, 302, 560, 400), rect(SB, 0, 598, TH))


@base("F", 600)
def _F():
    return union(rect(SB, 0, SB + T, CAP), rect(SB, CAP - TH, 578, CAP),
                 rect(SB, 284, 544, 382))


@base("G", 738)
def _G():
    cx, cy, rx, ry = 368, 350, 330, 350 + OS
    bar_top, a = 372, 41
    r = ring(cx, cy, rx, ry, TR, TH)
    ta = math.tan(math.radians(a))
    # open the right side between the bar and the upper terminal
    cut = poly([(cx + (bar_top - cy) / ta, bar_top), (cx + 2000, bar_top),
                (cx + 2000, cy + 2000 * ta)])
    bar = rect(cx + 56, bar_top - TH, cx + rx, bar_top) & ellipse(cx, cy, rx, ry)
    return (r - cut) | bar


@base("H", 760)
def _H():
    return union(rect(SB, 0, SB + T, CAP), rect(698 - T, 0, 698, CAP),
                 rect(SB, 300, 698, 400))


@base("I", 272)
def _I():
    return rect(SB, 0, SB + T, CAP)


@base("J", 560)
def _J():
    cx, cy = 268, 236
    hook = ring(cx, cy, 232, cy + OS, T + 2, TH) & rect(-100, -100, 600, cy)
    hook = hook - rect(-100, 196, cx, 400)
    return hook | rect(500 - T, cy - 1, 500, CAP)


@base("K", 708)
def _K():
    stem = rect(SB, 0, SB + T, CAP)
    arm = diag((100, 196), (596, CAP), 118) & rect(SB + 40, 0, 900, CAP)
    # the leg leaves the arm at y = 410
    x410 = 100 + (596 - 100) * (410 - 196) / float(CAP - 196)
    leg = diag((x410, 410), (616, 0), 124)
    return stem | arm | leg


@base("L", 576)
def _L():
    return rect(SB, 0, SB + T, CAP) | rect(SB, 0, 558, TH)


@base("M", 884)
def _M():
    v = vee(SB, 822, CAP, 0, 152, 120)
    return union(rect(SB, 0, SB + T, CAP), rect(822 - T, 0, 822, CAP), v)


@base("N", 762)
def _N():
    return union(rect(SB, 0, SB + T, CAP), rect(700 - T, 0, 700, CAP),
                 poly([(SB, CAP), (SB + 164, CAP), (700, 0), (700 - 164, 0)]))


@base("O", 754)
def _O():
    return ring(377, 350, 337, 350 + OS, TR, TH)


@base("P", 664)
def _P():
    return rect(SB, 0, SB + T, CAP) | bowl(SB, 296, CAP, 640, 206, TR, 100, TH, SB + T)


@base("Q", 754)
def _Q():
    tail = diag((440, 196), (650, -46), 112)
    return _O() | tail


@base("R", 700)
def _R():
    stem = rect(SB, 0, SB + T, CAP)
    b = bowl(SB, 318, CAP, 636, 196, TR, 100, TH, SB + T)
    leg = diag((404, 330), (600, 0), 126)
    return stem | b | leg


@base("S", 640)
def _S():
    return stroke([(530, 560, 128, 108), (322, 660, 180, 104),
                   (142, 524, 270, 122), (320, 356, -22, 116, 1.1, 1.1),
                   (506, 190, 270, 124), (316, 40, 180, 104),
                   (92, 152, 124, 110)])


@base("T", 640)
def _T():
    return rect(22, CAP - TH, 618, CAP) | rect(320 - T / 2.0, 0, 320 + T / 2.0, CAP)


@base("U", 744)
def _U():
    outer = dome(SB, 682, CAP + OS, 300, -100).flip_y(CAP / 2.0)
    inner = dome(SB + T, 682 - T, CAP - TH, 172, -100, KI).flip_y(CAP / 2.0)
    return (outer - inner) & rect(0, -50, 800, CAP)


@base("V", 712)
def _V():
    return vee(8, 704, CAP, 0, 166, 116)


@base("W", 1024)
def _W():
    w = 112
    xs = [12 + 84, 290, 512, 734, 1012 - 84]
    parts = [diag((xs[0], CAP), (xs[1], 0), w), diag((xs[2], CAP), (xs[1], 0), w),
             diag((xs[2], CAP), (xs[3], 0), w), diag((xs[4], CAP), (xs[3], 0), w)]
    return union(*parts)


@base("X", 696)
def _X():
    return diag((108, CAP), (598, 0), 120) | diag((592, CAP), (102, 0), 120)


@base("Y", 692)
def _Y():
    return poly([(2, CAP), (264, 288), (264, 0), (428, 0), (428, 288),
                 (690, CAP), (506, CAP), (346, 449), (186, CAP)])


@base("Z", 644)
def _Z():
    return union(rect(48, CAP - TH, 598, CAP), rect(40, 0, 606, TH),
                 poly([(410, CAP - TH), (598, CAP - TH), (228, TH), (40, TH)]))


# -- lowercase ---------------------------------------------------------------

LSB = 58           # side bearing of a lowercase stem
BOWL_R = 540       # right edge of the b / p bowl


def _lc_bowl():
    """The shared bowl of b / p (mirrored for a / d / g / q).  The counter
    is pushed towards the stem, so the bowl thins where it joins."""
    xs = LSB + LT
    outer = ellipse((80 + BOWL_R) / 2.0, 250, (BOWL_R - 80) / 2.0, 250 + LOS)
    xi_r = BOWL_R - LR
    inner = ellipse((140 + xi_r) / 2.0, 250, (xi_r - 140) / 2.0, 250 + LOS - LH, KI)
    return (outer - inner) - rect(-100, -100, xs - 40, 700)


B_W = 574          # advance of b d p q
A_W = 508


@base("b", B_W)
def _b():
    return rect(LSB, 0, LSB + LT, ASC) | _lc_bowl()


@base("p", B_W)
def _p():
    return rect(LSB, DESC, LSB + LT, XH) | _lc_bowl()


@base("d", B_W)
def _d():
    return _b().flip_x(B_W / 2.0)


@base("q", B_W)
def _q():
    return _p().flip_x(B_W / 2.0)


@base("a", A_W)
def _a():
    """Two-storey a: a stem, an arch ending in a cut terminal, and a low
    bowl that thins where it joins the stem."""
    xr = 456                       # right edge of the stem
    xs = xr - LT
    xl = 62                        # left edge of the arch
    top, ry = XH + LOS, 200
    arch = dome(xl, xr, top, ry, 0) - dome(xl + 128, xs, top - LH, 116, -50, KI)
    arch = arch - wedge((xl + xr) / 2.0, top - ry, 166, 262)
    by, bry = 141, 151             # the bowl
    outer = ellipse((28 + 424) / 2.0, by, (424 - 28) / 2.0, bry)
    inner = ellipse((28 + LR - 6 + 384) / 2.0, by + 2, (384 - 28 - LR + 6) / 2.0, bry - 80, KI)
    return union(rect(xs, 0, xr, top - ry + 1), arch, outer - inner)


@base("g", B_W - 4)
def _g():
    s = (rect(LSB, -40, LSB + LT, XH) | _lc_bowl()).flip_x(B_W / 2.0).moved(-4, 0)
    xr = B_W - LSB - 4             # right edge of the stem
    cx, cy = xr - 232, -40
    hook = ring(cx, cy, 232, 180, LT, LH) & rect(-100, -400, 800, cy + 1)
    hook = hook - wedge(cx, cy, 150, 212)
    return s | hook


@base("c", 496)
def _c():
    return _c_ring(274, 250, 242, 250 + LOS, LR, LH, 40, -40)


@base("e", 540)
def _e():
    cx, cy, rx, ry = 270, 250, 240, 250 + LOS
    bar_bot, a = 212, 38
    r = ring(cx, cy, rx, ry, LR, LH - 2)
    ta = math.tan(math.radians(a))
    cut = poly([(cx + (cy - bar_bot) / ta, bar_bot), (cx + 2000, bar_bot),
                (cx + 2000, cy - 2000 * ta)])
    bar = rect(cx - rx + 40, bar_bot, cx + rx - 40, bar_bot + 84)
    return (r - cut) | bar


@base("f", 352)
def _f():
    hook = ring(322, 548, 226, ASC + LOS - 548, LT, LH) & rect(0, 548, 356, 900)
    return union(rect(96, 0, 96 + LT, 549), hook, rect(18, XH - LH, 340, XH))


@base("t", 366)
def _t():
    hook = ring(322, 196, 226, 196 + LOS, LT, LH) & rect(0, -100, 358, 196)
    return union(rect(96, 195, 96 + LT, 650), hook, rect(18, XH - LH, 336, XH))


@base("h", 570)
def _h():
    return rect(LSB, 0, LSB + LT, ASC) | _n_arch()


def _arch(xl_o, xr_o, ry_o, xl_i, xr_i, th, ry_i, base=0):
    return (dome(xl_o, xr_o, XH + LOS, ry_o, base)
            - dome(xl_i, xr_i, XH + LOS - th, ry_i, base - 50, KI))


def _n_arch():
    xs = LSB + LT
    arch = _arch(88, 514, 208, 146, 514 - LT, LH + 2, 126)
    return arch - rect(-100, -100, xs - 40, 700)


@base("n", 570)
def _n():
    return rect(LSB, 0, LSB + LT, XH) | _n_arch()


@base("u", 570)
def _u():
    return _n().turned(285, 250)


@base("m", 850)
def _m():
    xs = LSB + LT
    a1 = _arch(88, 492, 196, 146, 492 - LT, LH + 2, 118) - rect(-100, -100, xs - 40, 700)
    a2 = a1.moved(492 - xs, 0)
    return union(rect(LSB, 0, xs, XH), rect(492 - LT, 0, 492, 392), a1, a2)


@base("r", 404)
def _r():
    xs = LSB + LT
    arm = _arch(88, 556, 222, 146, 440, LH + 14, 138)
    arm = arm & rect(xs - 40, 300, 396, 700)
    return rect(LSB, 0, xs, XH) | arm


@base("\u0131", 2 * LSB + LT)   # dotless i (also the base of every accented i)
def _dotlessi():
    return rect(LSB, 0, LSB + LT, XH)


@base("i", 2 * LSB + LT)
def _i():
    return _dotlessi() | disc(LSB + LT / 2.0, 656, 68)


@base("\u0237", 62 + LT + LSB)   # dotless j
def _dotlessj():
    cx, cy = 62 + LT - 226, -22
    hook = ring(cx, cy, 226, 198, LT, LH) & rect(-30, -400, 400, cy + 1)
    return rect(62, cy, 62 + LT, XH) | hook


@base("j", 62 + LT + LSB)
def _j():
    return _dotlessj() | disc(62 + LT / 2.0, 656, 68)


@base("l", 2 * LSB + LT)
def _l():
    return rect(LSB, 0, LSB + LT, ASC)


@base("k", 566)
def _k():
    xs = LSB + LT
    arm = diag((96, 120), (466, XH), 108) & rect(xs - 40, 0, 900, XH)
    x290 = 96 + (466 - 96) * (290 - 120) / float(XH - 120)
    leg = diag((x290, 290), (484, 0), 114)
    return union(rect(LSB, 0, xs, ASC), arm, leg)


@base("o", 552)
def _o():
    return ring(276, 250, 246, 250 + LOS, LR, LH)


@base("s", 492)
def _s():
    return stroke([(408, 398, 128, 98), (246, 463, 180, 94),
                   (122, 364, 270, 114), (246, 252, -20, 106, 1.1, 1.1),
                   (372, 140, 270, 118), (242, 37, 180, 94),
                   (74, 112, 124, 100)])


@base("v", 540)
def _v():
    return vee(6, 534, XH, 0, 144, 104)


@base("w", 808)
def _w():
    w = 104
    xs = [10 + 70, 232, 404, 576, 798 - 70]
    return union(diag((xs[0], XH), (xs[1], 0), w), diag((xs[2], XH), (xs[1], 0), w),
                 diag((xs[2], XH), (xs[3], 0), w), diag((xs[4], XH), (xs[3], 0), w))


@base("x", 530)
def _x():
    return diag((94, XH), (444, 0), 110) | diag((436, XH), (86, 0), 110)


@base("y", 540)
def _y():
    k = (270 - 52 - 6) / 500.0               # same slope as v
    w = 144
    tail = poly([(534, XH), (534 - w, XH),
                 (534 - w - k * (XH - DESC), DESC), (534 - k * (XH - DESC), DESC)])
    arm = poly([(6, XH), (6 + w, XH), (6 + w + k * 430, XH - 430), (6 + k * 430, XH - 430)])
    return tail | arm


@base("z", 504)
def _z():
    return union(rect(42, XH - LH, 462, XH), rect(36, 0, 468, LH),
                 poly([(286, XH - LH), (462, XH - LH), (212, LH), (36, LH)]))


# -- digits (tabular: every digit shares one advance) -------------------------

DIGIT_W = 600


@base("0", DIGIT_W)
def _0():
    return ring(300, 350, 244, 350 + OS, 152, TH)


@base("1", DIGIT_W)
def _1():
    return rect(292, 0, 440, CAP) | poly([(292, CAP), (112, 566), (112, 434), (300, 570)])


@base("2", DIGIT_W)
def _2():
    neck = stroke([(98, 512, 82, 108), (290, 660, 0, 104), (462, 500, 270, 122),
                   (330, 296, 228, 120), (30, 26, 222, 118)])
    neck = neck & rect(52, 0, 600, 800)
    return neck | rect(52, 0, 552, TH)


@base("3", DIGIT_W)
def _3():
    top = stroke([(98, 560, 62, 108), (286, 660, 0, 104), (430, 526, 270, 120),
                  (296, 378, 180, 100)])
    bot = stroke([(270, 378, 0, 100), (468, 198, 270, 124), (284, 40, 180, 104),
                  (72, 150, 122, 108)])
    return top | bot


@base("4", DIGIT_W)
def _4():
    band = poly([(22, 258), (346, CAP), (524, CAP), (200, 258)])
    return union(band & rect(0, 156, 524, CAP), rect(22, 156, 582, 258),
                 rect(376, 0, 524, CAP))


@base("5", DIGIT_W)
def _5():
    b = stroke([(152, 378, 52, 106), (316, 430, 0, 104), (470, 236, 270, 124),
                (288, 40, 180, 104), (68, 148, 122, 108)])
    return union(rect(102, CAP - TH, 524, CAP), rect(102, 338, 250, CAP), b)


@base("6", DIGIT_W)
def _6():
    r = ring(300, 232, 246, 232 + OS, 152, 102)
    arm = stroke([(130, 232, 90, 122), (344, 660, 0, 104), (510, 570, -52, 108)])
    return r | arm


@base("7", DIGIT_W)
def _7():
    return rect(40, CAP - TH, 560, CAP) | poly([(396, CAP - TH), (560, CAP - TH),
                                                 (326, 0), (162, 0)])


@base("8", DIGIT_W)
def _8():
    return (ring(300, 518, 206, 194, 144, 98) | ring(300, 207, 244, 219, 152, 100))


@base("9", DIGIT_W)
def _9():
    return _6().turned(300, 350)


# -- D with stroke ------------------------------------------------------------

@base("\u0110", 732)   # Đ
def _Dstroke():
    return _D().moved(10, 0) | rect(6, 304, 356, 396)


@base("\u0111", B_W + 12)   # đ
def _dstroke():
    return _d() | rect(292, 580, 566, 660)


# -- punctuation and symbols ---------------------------------------------------

DOT = 68           # radius of the full stop


@base(" ", 250)
def _space():
    return Shape()


@base("\u00a0", 250)
def _nbsp():
    return Shape()


def _dot(cx, cy=DOT):
    return disc(cx, cy, DOT)


def _comma_shape(cx, cy=DOT):
    """A full stop with a tail swept down to the left."""
    p = Path()
    pen = p.getPen()
    k = 1.0 / _SX
    pen.moveTo((cx + DOT * k, cy))
    pen.curveTo((cx + DOT * k, cy - 100), (cx + 30 * k, cy - 170), (cx - 52 * k, cy - 208))
    pen.lineTo((cx - 78 * k, cy - 176))
    pen.curveTo((cx - 30 * k, cy - 144), (cx - 6 * k, cy - 100), (cx - 8 * k, cy - 54))
    pen.closePath()
    return disc(cx, cy, DOT) | Shape(p)


@base(".", 250)
def _period():
    return _dot(125)


@base(",", 250)
def _comma():
    return _comma_shape(125)


@base(":", 250)
def _colon():
    return _dot(125) | _dot(125, XH - DOT - 6)


@base(";", 250)
def _semicolon():
    return _comma_shape(125) | _dot(125, XH - DOT - 6)


@base("\u2026", 750)   # ellipsis
def _ellipsis():
    return union(_dot(125), _dot(375), _dot(625))


@base("!", 270)
def _excl():
    return poly([(58, CAP), (212, CAP), (190, 230), (80, 230)]) | _dot(135)


@base("?", 540)
def _quest():
    h = stroke([(96, 524, 76, 108), (262, 660, 0, 102), (408, 526, 270, 120),
                (318, 372, 222, 114, 1.0, 0.8), (262, 226, 270, 112, 0.8)])
    return h | _dot(262)


def _tick(cx):
    return poly([(cx - 46, CAP), (cx + 46, CAP), (cx + 32, 440), (cx - 32, 440)])


@base("'", 190)
def _apos():
    return _tick(95)


@base('"', 350)
def _quot():
    return _tick(95) | _tick(255)


@base("\u2019", 250)   # right single quote
def _rsquo():
    return _comma_shape(125).moved(0, CAP - 2 * DOT)


@base("\u2018", 250)   # left single quote
def _lsquo():
    return _rsquo().turned(125, CAP - 150)


@base("\u201d", 430)
def _rdquo():
    return _rsquo() | _rsquo().moved(180, 0)


@base("\u201c", 430)
def _ldquo():
    return _lsquo() | _lsquo().moved(180, 0)


@base("-", 380)
def _hyphen():
    return rect(44, 232, 336, 330)


@base("\u2013", 560)   # en dash
def _endash():
    return rect(40, 236, 520, 326)


@base("\u2014", 900)   # em dash
def _emdash():
    return rect(40, 236, 860, 326)


def _paren():
    outer = ellipse(402, 300, 350, 620)
    inner = ellipse(470, 300, 290, 680)
    return (outer - inner) & rect(0, -160, 290, 760)


@base("(", 330)
def _lparen():
    return _paren()


@base(")", 330)
def _rparen():
    return _paren().flip_x(165)


@base("[", 330)
def _lbrack():
    return union(rect(72, -150, 200, 750), rect(72, 662, 296, 750),
                 rect(72, -150, 296, -62))


@base("]", 330)
def _rbrack():
    return _lbrack().flip_x(165)


@base("/", 440)
def _slash():
    return diag((92, -100), (348, 750), 96)


@base("\\", 440)
def _backslash():
    return _slash().flip_x(220)


@base("%", 900)
def _percent():
    z = ring(196, 518, 164, 194, 106, 76)
    return union(z, z.turned(450, 350), diag((256, 0), (644, CAP), 84))


@base("@", 930)
def _at():
    w = 70
    spiral = stroke([(596, 470, 270, w), (596, 218, 270, w), (676, 132, 0, w),
                     (810, 300, 90, w), (464, 669, 180, w), (99, 280, 270, w),
                     (470, -109, 0, w), (742, -42, 34, w)])
    return spiral | ring(446, 290, 190, 198, (w + 6) / _SX, w - 4)


@base("#", 680)
def _hash():
    return union(diag((190, 0), (262, CAP), 90), diag((418, 0), (490, CAP), 90),
                 rect(36, 204, 644, 290), rect(36, 410, 644, 496))


@base("&", 760)
def _amp():
    s = stroke([(690, -40, 130, 116), (290, 436, 130, 114), (200, 566, 90, 106),
                (330, 664, 0, 92), (460, 566, 270, 106), (300, 380, 214, 112),
                (142, 190, 270, 124), (326, 40, 0, 102), (606, 372, 68, 108)])
    return s & rect(0, -50, 900, 800) & halfplane(0, 0, 0)


@base("*", 480)
def _star():
    c = (240, 520)
    parts = []
    for ang in (90, 30, 150):
        dx, dy = 170 * math.cos(math.radians(ang)), 170 * math.sin(math.radians(ang))
        a, b = (c[0] - dx, c[1] - dy), (c[0] + dx, c[1] + dy)
        ln = 340.0
        px, py = -(b[1] - a[1]) / ln * 48, (b[0] - a[0]) / ln * 48
        parts.append(poly([(a[0] + px, a[1] + py), (b[0] + px, b[1] + py),
                           (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)]))
    return union(*parts)


@base("+", 560)
def _plus():
    return rect(52, 244, 508, 346) | rect(216, 62, 344, 528)


@base("=", 560)
def _equal():
    return rect(52, 360, 508, 456) | rect(52, 134, 508, 230)


@base("<", 560)
def _lt():
    return (diag((70, 295), (470, 540), 98) | diag((470, 50), (70, 295), 98)) \
        & rect(60, 0, 494, 600)


@base(">", 560)
def _gt():
    return _lt().flip_x(280)


@base("_", 560)
def _underscore():
    return rect(0, -170, 560, -70)


@base("~", 560)
def _asciitilde():
    return tilde_shape(236, 295, 50, 80).moved(280, 0)


# --------------------------------------------------------------------------
# Composition: build every precomposed letter from its NFD decomposition.
# --------------------------------------------------------------------------

BASE_CACHE = {}


def squeeze_of(ch):
    return CAP_SX if ch.isupper() else LC_SX


def base_shape(ch):
    """The finished (squeezed) shape of a base character and its advance."""
    global _SX
    if ch not in BASE_CACHE:
        fn, width = BASE[ch]
        _SX = squeeze_of(ch)
        try:
            shape = fn()
        finally:
            sx, _SX = _SX, 1.0
        BASE_CACHE[ch] = (shape.scaled(sx, 1), width * sx)
    return BASE_CACHE[ch]


# Where the marks sit horizontally when the middle of the ink is not right
# (on the wide grid, like the letters themselves).
TOP_X = {"y": 270.0, "a": 252.0, "d": 262.0, "g": 276.0, "r": 150.0,
         "L": 136.0, "l": 125.0, "t": 163.0}
BOTTOM_X = {"y": 436.0, "r": 125.0, "g": 276.0}
# Root of the horn: (x, y) on the upper right of the letter.
HORN_ROOT = {"O": (606, 606), "o": (442, 410), "U": (640, 590), "u": (466, 392)}
HORN_EXTRA = {"O": 56, "o": 62, "U": 84, "u": 84}       # added advance
DOTLESS = {"i": "\u0131", "j": "\u0237"}

# Added to both side bearings after the squeeze, so the fit stays open.
FIT_CAP, FIT_LC, FIT_DIGIT = 12, 8, 10
GAP = 52           # letter -> first mark
STACK = 16         # shape mark -> stacked tone mark
# Tone mark at the right shoulder of a circumflex: (dx, dy) from the
# circumflex's own position.
SIDE = {"\u0301": (160, 66), "\u0300": (140, 92), "\u0309": (182, 66)}
SIDE_SHIFT = {"\u0301": -38, "\u0300": -36, "\u0309": -38}


def compose(ch):
    """Return (shape, width) for a precomposed character, or None if it
    cannot be built from a known base letter plus known marks."""
    nfd = unicodedata.normalize("NFD", ch)
    if len(nfd) < 2 or nfd[0] not in BASE:
        return None
    letter, marks = nfd[0], list(nfd[1:])
    if any(m not in MARK_SHAPES for m in marks):
        return None
    if HORN in marks and letter not in HORN_ROOT:
        return None

    has_above = any(m in SHAPE_MARKS or m in TONE_MARKS for m in marks)
    drawn = DOTLESS[letter] if (has_above and letter in DOTLESS) else letter
    shape, width = base_shape(drawn)
    bx0, by0, bx1, by1 = shape.bbox()
    is_cap = letter.isupper()
    table = MARK_SHAPES_CAP if is_cap else MARK_SHAPES

    def height(m):
        b = table[m].bbox()
        return b[3]

    # the line the marks stand on: cap height / x-height / the letter's top
    top = by1
    for nominal in (XH, CAP):
        if abs(by1 - nominal) <= 16:
            top = nominal
    sx = squeeze_of(letter)
    ax = TOP_X[letter] * sx if letter in TOP_X else (bx0 + bx1) / 2.0
    out = shape

    y = top + (GAP - 12 if is_cap else GAP)
    shapes = [m for m in marks if m in SHAPE_MARKS]
    tones = [m for m in marks if m in TONE_MARKS]
    if shapes:
        sm = shapes[0]
        if sm == "\u0302" and tones and tones[0] in SIDE:
            dx, dy = SIDE[tones[0]]
            dx *= MARK_SX
            if is_cap:
                dy *= CAP_MARK_SCALE
            # nudge the pair left so that it stays balanced over the letter
            sh = SIDE_SHIFT[tones[0]] * MARK_SX
            side = (SIDE_SHAPES_CAP if is_cap else SIDE_SHAPES)[tones[0]]
            out = out | table[sm].moved(ax + sh, y)
            out = out | side.moved(ax + sh + dx, y + dy)
        else:
            out = out | table[sm].moved(ax, y)
            if tones:
                out = out | table[tones[0]].moved(ax, y + height(sm) + (STACK - 6 if is_cap else STACK))
    elif tones:
        out = out | table[tones[0]].moved(ax, y)

    # a mark wider than a narrow letter (i, I): widen the letter around it
    mx0, _, mx1, _ = out.bbox()
    pad = max(8 - mx0, mx1 - (width - 8), 0)
    if pad and letter in "iIl":
        out = out.moved(pad, 0)
        width += 2 * pad
        ax += pad
        bx0 += pad
        bx1 += pad

    if HORN in marks:
        hx, hy = HORN_ROOT[letter]
        out = out | MARK_SHAPES[HORN].moved(hx * sx, hy)
        width += HORN_EXTRA[letter]
    if DOT_BELOW in marks:
        bx = BOTTOM_X[letter] * sx if letter in BOTTOM_X else (bx0 + bx1) / 2.0
        out = out | MARK_SHAPES[DOT_BELOW].moved(bx, min(by0, 0) - 46 if letter != "y" else -46)
    return out, width


def vietnamese_codepoints():
    """Every codepoint this font must cover: the base repertoire plus each
    precomposed character that Unicode builds from those bases and our
    marks -- which is exactly the Vietnamese set (Latin Extended-A letters
    used by Vietnamese, and the whole U+1EA0..U+1EF9 block)."""
    candidates = set(BASE)
    candidates.update(chr(cp) for cp in range(0x00C0, 0x0100))
    candidates.update(chr(cp) for cp in range(0x0100, 0x0180))
    candidates.update(chr(cp) for cp in (0x01A0, 0x01A1, 0x01AF, 0x01B0))  # Ơ ơ Ư ư
    candidates.update(chr(cp) for cp in range(0x1EA0, 0x1F00))
    out = set()
    for ch in candidates:
        if ch in BASE or compose(ch) is not None:
            out.add(ch)
    return sorted(out)


# --------------------------------------------------------------------------
# Kerning.  Pairs are written between base letters; every accented letter
# kerns like its base letter on its left side, and on its right side too
# unless it carries a mark above (which would run into T, V, W, Y ...).
# --------------------------------------------------------------------------

KERN_GROUPS_L = {      # shape of the RIGHT edge of the left-hand glyph
    "A": "A", "T": "T", "V": "VW", "Y": "Y", "L": "L", "P": "P", "F": "F",
    "K": "KX", "O": "ODQ", "R": "R", "o": "obpe", "r": "r", "v": "vwy",
    "k": "kx", "f": "f", "t": "t", "a_": "ahmnu",
}
KERN_GROUPS_R = {      # shape of the LEFT edge of the right-hand glyph
    "A": "A", "T": "T", "V": "VW", "Y": "Y", "O": "OCGQ", "J": "J",
    "o": "ocdegq", "a": "a", "n": "nmrpu", "v": "vwy", "s": "s",
    "t": "t", "f": "f", "x": "xz", "dot": ".,…",
}
KERN_PAIRS = {         # (left group, right group) -> adjustment
    ("A", "T"): -84, ("A", "V"): -74, ("A", "Y"): -88, ("A", "O"): -24,
    ("A", "v"): -40, ("A", "t"): -14,
    ("T", "A"): -84, ("T", "O"): -22, ("T", "J"): -70, ("T", "o"): -84,
    ("T", "a"): -84, ("T", "n"): -62, ("T", "v"): -52, ("T", "s"): -72,
    ("T", "x"): -52, ("T", "dot"): -90,
    ("V", "A"): -74, ("V", "O"): -18, ("V", "J"): -60, ("V", "o"): -46,
    ("V", "a"): -46, ("V", "n"): -28, ("V", "s"): -36, ("V", "dot"): -84,
    ("Y", "A"): -88, ("Y", "O"): -30, ("Y", "J"): -74, ("Y", "o"): -82,
    ("Y", "a"): -82, ("Y", "n"): -52, ("Y", "s"): -64, ("Y", "v"): -30,
    ("Y", "dot"): -94,
    ("L", "T"): -92, ("L", "V"): -80, ("L", "Y"): -94, ("L", "O"): -22,
    ("L", "v"): -52,
    ("P", "A"): -66, ("P", "J"): -72, ("P", "dot"): -110, ("P", "o"): -14,
    ("P", "a"): -14,
    ("F", "A"): -62, ("F", "J"): -72, ("F", "dot"): -100, ("F", "o"): -22,
    ("F", "a"): -22,
    ("K", "O"): -30, ("K", "o"): -30, ("K", "v"): -36, ("K", "a"): -22,
    ("O", "A"): -24, ("O", "T"): -22, ("O", "V"): -18, ("O", "Y"): -30,
    ("O", "dot"): -30,
    ("R", "T"): -18, ("R", "V"): -16, ("R", "Y"): -24, ("R", "o"): -10,
    ("o", "v"): -14, ("o", "x"): -16, ("o", "T"): -84, ("o", "V"): -46,
    ("o", "Y"): -82,
    ("a_", "T"): -62, ("a_", "V"): -28, ("a_", "Y"): -52,
    ("r", "dot"): -70, ("r", "o"): -12, ("r", "a"): -12,
    ("v", "dot"): -62, ("v", "o"): -14, ("v", "a"): -14, ("v", "T"): -52,
    ("k", "o"): -22, ("k", "a"): -16,
    ("f", "dot"): -40, ("f", "o"): -10,
    ("t", "T"): -30,
}
TALL_LEFT = set("TVWYPFK")    # letters that overhang whatever follows


def kerning_pairs(chars):
    """Expand KERN_PAIRS to every (left char, right char) in the font."""
    def base_of(ch):
        nfd = unicodedata.normalize("NFD", ch)
        return nfd[0], nfd[1:]

    left_of, right_of = {}, {}
    for ch in chars:
        b, marks = base_of(ch)
        if b == "\u0111":
            b = "d"
        if b == "\u0110":
            b = "D"
        above = any(m in SHAPE_MARKS or m in TONE_MARKS for m in marks)
        horn = HORN in marks
        for g, members in KERN_GROUPS_L.items():
            if b in members and not horn:
                left_of[ch] = (g, above)
        for g, members in KERN_GROUPS_R.items():
            if b in members:
                right_of[ch] = (g, above)
    out = {}
    for lch, (lg, labove) in left_of.items():
        for rch, (rg, rabove) in right_of.items():
            v = KERN_PAIRS.get((lg, rg))
            if not v:
                continue
            v = int(round(v * 0.78))
            lb, rb = base_of(lch)[0], base_of(rch)[0]
            # an accent next to an overhanging capital: back off
            if rabove and lb in TALL_LEFT and rb.islower():
                v = int(v * 0.25)
            if labove and rb in "TVWY" and lb.islower():
                v = int(v * 0.25)
            if v:
                out[(lch, rch)] = v
    return out


# --------------------------------------------------------------------------
# Assembly with fontTools.
# --------------------------------------------------------------------------

def glyph_name(ch):
    cp = ord(ch)
    if cp in agl.UV2AGL and cp < 0x80:
        return agl.UV2AGL[cp]
    return "uni%04X" % cp


def to_glyph(shape):
    """Clean up a shape and emit a TrueType glyph (outer contours clockwise,
    quadratic curves)."""
    path = _path_simplify(shape.path, fix_winding=True, keep_starting_points=False)
    clean = Path()           # drop microscopic slivers left by the booleans
    for contour in path.contours:
        if abs(contour.area) >= 60:
            clean.addPath(contour)
    path = clean
    area = AreaPen()
    path.draw(area)
    pen = TTGlyphPen(None)
    target = Cu2QuPen(pen, max_err=0.6, reverse_direction=area.value > 0)
    path.draw(target)
    return pen.glyph()


def build(out_path):
    glyphs = {}       # glyph name -> fontTools glyph
    advances = {}     # glyph name -> advance width
    cmap = {}         # codepoint -> glyph name

    def register(name, shape, width):
        glyphs[name] = to_glyph(shape)
        advances[name] = int(round(width))

    # .notdef: a hollow box
    register(".notdef", rect(60, 0, 440, CAP) - rect(130, 70, 370, CAP - 70), 500)
    order = [".notdef"]

    # the combining marks themselves: zero advance, drawn over the space to
    # the left so that a mark typed after a lowercase letter lands on it
    for mch in sorted(MARK_SHAPES):
        if mch == HORN:
            s = MARK_SHAPES[mch].moved(-90, 400)
        elif mch == DOT_BELOW:
            s = MARK_SHAPES[mch].moved(-225, -46)
        else:
            s = MARK_SHAPES[mch].moved(-225, XH + GAP)
        name = "uni%04X" % ord(mch)
        register(name, s, 0)
        cmap[ord(mch)] = name
        order.append(name)

    chars = vietnamese_codepoints()
    for ch in chars:
        name = glyph_name(ch)
        shape, width = base_shape(ch) if ch in BASE else compose(ch)
        first = unicodedata.normalize("NFD", ch)[0]
        fit = FIT_CAP if first.isupper() else FIT_LC if first.isalpha() else \
            FIT_DIGIT if first.isdigit() else 0
        shape, width = shape.moved(fit, 0), width + 2 * fit
        register(name, shape, width)
        cmap[ord(ch)] = name
        order.append(name)

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    glyf = fb.font["glyf"]
    metrics = {}
    for name in order:
        g = glyf[name]
        metrics[name] = (advances[name], g.xMin if g.numberOfContours else 0)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=830, descent=-290, lineGap=90)
    fb.setupNameTable({
        "familyName": FONT_NAME,
        "styleName": STYLE_NAME,
        "uniqueFontIdentifier": "%s %s: %s" % (FONT_NAME, STYLE_NAME, VERSION),
        "fullName": "%s %s" % (FONT_NAME, STYLE_NAME),
        "psName": "%s-%s" % (FONT_NAME.replace(" ", ""), STYLE_NAME),
        "version": "Version %s" % VERSION,
    })
    fb.setupOS2(
        sTypoAscender=830, sTypoDescender=-290,
        usWinAscent=900, usWinDescent=330,
        sxHeight=XH, sCapHeight=CAP,
        usWeightClass=700, fsSelection=0x0020,       # bold
    )
    fb.setupPost()
    fb.setupHead(fontRevision=float(VERSION), macStyle=0x0001)

    # kerning (GPOS 'kern')
    pairs = kerning_pairs(chars)
    lines = ["feature kern {"]
    for (l, r), v in sorted(pairs.items()):
        lines.append("  pos %s %s %d;" % (glyph_name(l), glyph_name(r), v))
    lines.append("} kern;")
    fb.addOpenTypeFeatures("\n".join(lines))

    fb.save(out_path)
    return len(order), len(cmap)


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    fname = "%s-%s.ttf" % (FONT_NAME.replace(" ", ""), STYLE_NAME)
    n_glyphs, n_cmap = build(os.path.join(here, fname))
    print("built %s: %d glyphs, %d codepoints in cmap" % (fname, n_glyphs, n_cmap))
