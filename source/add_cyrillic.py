"""Add Russian Cyrillic (А–Я, а–я, Ё ё) and № to Eight Mile Sans.

Run it on the output of make_ems.py (it can write over its input):

    python3 add_cyrillic.py EightMileSans.glyphs EightMileSans.glyphs

Outfit has no Cyrillic, so every letter is built here, per master, from the
font's own parts:
  - letters that look the same as Latin ones (А В Е К М Н О Р С Т Х, а е о р
    с у х) are components of the Latin glyph, so they can never drift apart;
  - the rest are assembled from stems, bars, bowls and diagonals measured
    from that master's Latin glyphs (H, E, N, K, P, B, O, U, C, R, A, V and
    their lowercase partners), so weights and proportions follow the Latin
    and the three masters stay interpolation-compatible.

This is a first pass meant to be refined by eye in Glyphs. Running it again
replaces the glyphs it made before.

Usage: python3 add_cyrillic.py <in.glyphs> <out.glyphs>
"""
import math
import sys

import glyphsLib
from glyphsLib.classes import GSAnchor, GSComponent, GSGlyph, GSLayer, GSNode, GSPath
from glyphsLib.types import Point

SRC, OUT = sys.argv[1], sys.argv[2]
font = glyphsLib.GSFont(SRC)

L_, C_, O_ = 'line', 'curve', 'offcurve'


# ---------- contour helpers ----------
# A contour is a list of [x, y, type, smooth]. Outer contours run
# counter-clockwise and counters clockwise, as in the rest of the font.

def layer(name, mid):
    return font.glyphs[name].layers[mid]


def contours(name, mid, which=None):
    paths = layer(name, mid).paths
    idx = range(len(paths)) if which is None else which
    return [[[n.position.x, n.position.y, n.type, n.smooth] for n in paths[i].nodes]
            for i in idx]


def reverse(c):
    # the segment type lives on the node that ends the segment, so after
    # reversing each on-curve node takes the type of the next one
    on = [i for i, n in enumerate(c) if n[2] != O_]
    nxt = {i: c[on[(k + 1) % len(on)]][2] for k, i in enumerate(on)}
    return [[c[i][0], c[i][1], nxt.get(i, c[i][2]), c[i][3]]
            for i in range(len(c) - 1, -1, -1)]


def tf(cs, fn):
    return [[[*fn(x, y), t, s] for x, y, t, s in c] for c in cs]


def move(cs, dx=0, dy=0):
    return tf(cs, lambda x, y: (x + dx, y + dy))


def mirror(cs, ax):
    return [reverse(c) for c in tf(cs, lambda x, y: (2 * ax - x, y))]


def remap(keys):
    """Piecewise-linear map through [(src, dst), ...], src ascending."""
    def f(v):
        if v <= keys[0][0]:
            return v + keys[0][1] - keys[0][0]
        for (a, A), (b, B) in zip(keys, keys[1:]):
            if v <= b:
                return A + (v - a) * (B - A) / (b - a)
        return v + keys[-1][1] - keys[-1][0]
    return f


def xmap(cs, keys):
    f = remap(keys)
    return tf(cs, lambda x, y: (f(x), y))


def bounds(cs):
    xs = [n[0] for c in cs for n in c]
    ys = [n[1] for c in cs for n in c]
    return min(xs), min(ys), max(xs), max(ys)


def rect(x0, y0, x1, y1):
    return [[x1, y0, L_, False], [x1, y1, L_, False],
            [x0, y1, L_, False], [x0, y0, L_, False]]


def poly(pts):
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
    if area < 0:
        pts = pts[::-1]
    return [[x, y, L_, False] for x, y in pts]


def slant(xb, yb, xt, yt, perp):
    """Straight stroke along (xb,yb)-(xt,yt), cut flat at both ends,
    with the given perpendicular thickness."""
    w = perp * math.hypot(xt - xb, yt - yb) / (yt - yb)
    return poly([(xb - w / 2, yb), (xb + w / 2, yb), (xt + w / 2, yt), (xt - w / 2, yt)])


def hwidth(perp, dx, dy):
    return perp * math.hypot(dx, dy) / dy


def bez(p, t):
    """Point at t on the cubic with the four control points p."""
    a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
    return tuple(a * p[0][i] + b * p[1][i] + c * p[2][i] + d * p[3][i] for i in (0, 1))


def split(p, t):
    """The cubic p cut at t, as two sets of control points."""
    mix = lambda a, b: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    ab, bc, cd = mix(p[0], p[1]), mix(p[1], p[2]), mix(p[2], p[3])
    abc, bcd = mix(ab, bc), mix(bc, cd)
    m = mix(abc, bcd)
    return [p[0], ab, abc, m], [m, bcd, cd, p[3]]


def meet(p, q, steps=200):
    """(t, u) where the cubics p and q cross: found on their chords, then
    refined by Newton's method."""
    def crossing(a, b, c, d):
        den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
        if den == 0:
            return None
        s = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den
        r = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / den
        return (s, r) if 0 <= s <= 1 and 0 <= r <= 1 else None

    ps = [bez(p, i / steps) for i in range(steps + 1)]
    qs = [bez(q, i / steps) for i in range(steps + 1)]
    found = []
    for i in range(steps):
        for j in range(steps):
            hit = crossing(ps[i], ps[i + 1], qs[j], qs[j + 1])
            if hit:
                found.append(((i + hit[0]) / steps, (j + hit[1]) / steps))
    if not found:
        sys.exit('curves do not cross')
    t, u = found[0]
    for _ in range(8):
        a, b, h = bez(p, t), bez(q, u), 1e-6
        da = [(bez(p, t + h)[i] - a[i]) / h for i in (0, 1)]
        db = [(bez(q, u + h)[i] - b[i]) / h for i in (0, 1)]
        fx, fy = a[0] - b[0], a[1] - b[1]
        det = -da[0] * db[1] + db[0] * da[1]
        t -= (-fx * db[1] + db[0] * fy) / det
        u -= (da[0] * fy - da[1] * fx) / det
    return t, u


def ellipse(cx, cy, rx, ry, k):
    on = lambda x, y: [x, y, C_, True]
    off = lambda x, y: [x, y, O_, False]
    return [off(cx + k * rx, cy - ry), off(cx + rx, cy - k * ry), on(cx + rx, cy),
            off(cx + rx, cy + k * ry), off(cx + k * rx, cy + ry), on(cx, cy + ry),
            off(cx - k * rx, cy + ry), off(cx - rx, cy + k * ry), on(cx - rx, cy),
            off(cx - rx, cy - k * ry), off(cx - k * rx, cy - ry), on(cx, cy - ry)]


def ring(cx, cy, rx, ry, tv, th, R):
    """O-like ring: outer radii rx, ry; side strokes tv, top/bottom th."""
    return [ellipse(cx, cy, rx, ry, R.ko),
            reverse(ellipse(cx, cy, rx - tv, ry - th, R.ki))]


def dbowl(xr, yb, yt, tv, th, B, xl_top, xl_bot, rx=None):
    """P-style bowl: two bars running left (to xl_top / xl_bot) into a
    half-round on the right. Curve tension is taken from P (B)."""
    ym = (yb + yt) / 2
    rx = B.ratio * (yt - yb) / 2 if rx is None else rx
    xj = xr - rx
    xri, ybi, yti = xr - tv, yb + th, yt - th
    xji = xj - B.dj * tv
    rxi = xri - xji
    return [[xj, yb, L_, True],
            [xj + B.kxo * rx, yb, O_, False], [xr, ym - B.kyo * (ym - yb), O_, False],
            [xr, ym, C_, True],
            [xr, ym + B.kyo * (yt - ym), O_, False], [xj + B.kxo * rx, yt, O_, False],
            [xj, yt, C_, True],
            [xl_top, yt, L_, False], [xl_top, yti, L_, False], [xji, yti, L_, True],
            [xji + B.kxi * rxi, yti, O_, False], [xri, ym + B.kyi * (yti - ym), O_, False],
            [xri, ym, C_, True],
            [xri, ym - B.kyi * (ym - ybi), O_, False], [xji + B.kxi * rxi, ybi, O_, False],
            [xji, ybi, C_, True],
            [xl_bot, ybi, L_, False], [xl_bot, yb, L_, False]]


# ---------- measurements, per master ----------

class Spec(dict):
    __getattr__ = dict.__getitem__


def measure(m):
    mid = m.id
    cap, lc = Spec(), Spec()

    # stems, bars, spacing
    hx0, _, hx1, _ = bounds(contours('H', mid, [0]))
    cap.update(h=m.capHeight, sb=hx0, V=hx1 - hx0,
               span=bounds(contours('H', mid, [1]))[2] - hx0,
               Hb=bounds(contours('E', mid, [3]))[3] - bounds(contours('E', mid, [3]))[1])
    _, cb0, _, cb1 = bounds(contours('H', mid, [2]))
    _, eb0, _, eb1 = bounds(contours('E', mid, [2]))
    cap.update(cross=(cb0, cb1), mbar=(eb0, eb1),
               arm=bounds(contours('E', mid, [3]))[2] - hx0,
               tsb=bounds(contours('T', mid))[0])

    nx0, _, nx1, _ = bounds(contours('n', mid, [1]))
    lc.update(h=m.xHeight, sb=nx0, V=nx1 - nx0,
              span=bounds(contours('n', mid, [0]))[2] - nx0)
    _, tb0, _, tb1 = bounds(contours('t', mid, [1]))
    lc.update(Hb=tb1 - tb0,
              asc=bounds(contours('l', mid))[3], desc=bounds(contours('p', mid))[1])
    e = contours('e', mid, [0])[0]
    lc.mbar = (e[18][1], e[17][1])
    # bars inside lowercase bowls: as thick as e's crossbar (thinner than
    # the stems, so the counters stay open in the heavy weights)
    lc.bowl_th = lc.mbar[1] - lc.mbar[0]
    mid_y = (cb0 + cb1) / 2 * lc.h / cap.h
    lc.cross = (mid_y - lc.Hb / 2, mid_y + lc.Hb / 2)
    lc.arm = cap.arm * lc.span / cap.span
    lc.tsb = cap.tsb * lc.sb / cap.sb

    # diagonals: perpendicular stroke thickness of A's leg and v's arm
    a = contours('A', mid, [0])[0]
    cap.diag = (a[0][0] - a[7][0]) * math.cos(math.atan2(a[6][0] - a[7][0], a[6][1] - a[7][1]))
    v = contours('v', mid, [0])[0]
    lc.diag = (v[5][0] - v[6][0]) * math.cos(math.atan2(v[7][0] - v[6][0], v[6][1] - v[7][1]))

    # P's bowl: curve tension and shape, shared by every P-style bowl
    p = contours('P', mid, [0])[0]
    tv = p[3][0] - p[12][0]
    B = Spec(ratio=(p[3][0] - p[0][0]) / ((p[6][1] - p[0][1]) / 2),
             kxo=(p[1][0] - p[0][0]) / (p[3][0] - p[0][0]),
             kyo=(p[3][1] - p[2][1]) / (p[3][1] - p[0][1]),
             dj=(p[0][0] - p[9][0]) / tv,
             kxi=(p[10][0] - p[9][0]) / (p[12][0] - p[9][0]),
             kyi=(p[11][1] - p[12][1]) / (p[9][1] - p[12][1]))
    cap.B = lc.B = B
    cap.pbowl = Spec(xl=p[7][0] - hx0, xr=p[3][0] - hx0, h=p[6][1] - p[0][1],
                     tv=tv, th=p[7][1] - p[8][1])
    cap.pwidth = layer('P', mid).width

    # B's two bowls, as fractions, for В-like and З-like shapes
    b = contours('B', mid, [0])[0]
    cap.bb = Spec(top_xr=(b[10][0] - hx0) / cap.span, bot_xr=(b[3][0] - hx0) / cap.span,
                  top_rx=(b[10][0] - b[13][0]) / ((b[13][1] - b[25][1]) / 2),
                  bot_rx=(b[3][0] - b[0][0]) / ((b[22][1] - b[0][1]) / 2),
                  ym=((b[24][1] + b[23][1]) / 2) / cap.h,
                  th=b[14][1] - b[15][1], tv=b[3][0] - b[28][0])

    # O and o rings
    for S, g in ((cap, 'O'), (lc, 'o')):
        out, inn = contours(g, mid, [0, 1])
        ox0, oy0, ox1, oy1 = bounds([out])
        ix0, iy0, ix1, iy1 = bounds([inn])
        S.ring = Spec(ko=(out[0][0] - out[11][0]) / (out[2][0] - out[11][0]),
                      ki=(inn[11][0] - inn[0][0]) / (inn[11][0] - inn[2][0]),
                      tv=ox1 - ix1, th=oy1 - iy1, rx=(ox1 - ox0) / 2, ry=(oy1 - oy0) / 2,
                      cy=(oy0 + oy1) / 2, ov=-oy0, sb=ox0, rsb=layer(g, mid).width - ox1)

    # N's diagonal, for И-like shapes
    nd = contours('N', mid, [1])[0]       # (582,153) (163,700) (149,547) (568,0)
    s = (nd[0][0] - nd[1][0]) / (nd[1][1] - nd[0][1])
    th = (nd[1][0] + (nd[1][1] - 0) * s) - nd[3][0]
    cap.ndiag = th * math.cos(math.atan(s))
    cap.naT = nd[1][0] - hx0

    # M, for м
    mm = contours('M', mid, [0])[0]
    cap.M = Spec(aT=mm[13][0] - mm[14][0], vw=(mm[4][0] - mm[3][0]) / 2, yV=mm[3][1],
                 nw=(mm[12][0] - mm[11][0]) / 2, yN=mm[11][1],
                 span=mm[8][0] - mm[15][0])

    # R's bowl and leg, for я
    r = contours('R', mid, [0])[0]
    leg = contours('R', mid, [2])[0]      # (612,0) (329,343) (222,304) (467,0)
    cap.R = Spec(xr=(r[3][0] - hx0) / cap.span, yb=r[0][1] / cap.h,
                 rx=(r[3][0] - r[0][0]) / ((r[6][1] - r[0][1]) / 2),
                 bot=((leg[0][0] + leg[3][0]) / 2 - hx0) / cap.span,
                 top=((leg[1][0] + leg[2][0]) / 2 - hx0) / cap.span,
                 ytop=((leg[1][1] + leg[2][1]) / 2) / cap.h,
                 perp=(leg[0][0] - leg[3][0]) * math.cos(math.atan2(leg[0][0] - leg[1][0], leg[1][1])),
                 rsb=layer('R', mid).width - leg[0][0])

    # V, for У
    vv = contours('V', mid, [0])[0]       # (394,0) (679,700) (556,700) (333,133) ...
    cap.Vg = Spec(perp=(vv[1][0] - vv[2][0]) * math.cos(math.atan2(vv[1][0] - vv[0][0], vv[1][1])),
                  sb=vv[6][0], top_l=(vv[5][0] + vv[6][0]) / 2, top_r=(vv[1][0] + vv[2][0]) / 2,
                  rsb=layer('V', mid).width - vv[1][0])

    cap.dd = round(0.2 * cap.h)          # descender of Д Ц Щ
    lc.dd = round(0.3 * lc.h)
    lc.B = B
    return cap, lc


SPEC = {m.id: measure(m) for m in font.masters}


# ---------- recipes ----------
# Each recipe takes (master, cap spec, lc spec) and returns a dict with
# 'paths', 'comps' [(glyph, (x, y))], 'width' and optional 'anchors'.

def G(paths=(), comps=(), width=0, anchors=None):
    return dict(paths=list(paths), comps=list(comps), width=width, anchors=anchors)


def comp(base):
    def r(m, cap, lc):
        return G(comps=[(base, (0, 0))], width=layer(base, m.id).width)
    return r


def copy_comps(src):
    def r(m, cap, lc):
        L = layer(src, m.id)
        return G(comps=[(c.name, (c.position.x, c.position.y)) for c in L.components],
                 width=L.width)
    return r


def stem(S, x, y0=0, y1=None):
    return rect(x, y0, x + S.V, S.h if y1 is None else y1)


# --- П Н Ш Щ Ц Г Т and lowercase partners

def pe(S):
    x1 = S.sb + S.span
    return G([stem(S, S.sb), stem(S, x1 - S.V), rect(S.sb, S.h - S.Hb, x1, S.h)],
             width=x1 + S.sb)


def en(S):
    x1 = S.sb + S.span
    return G([stem(S, S.sb), stem(S, x1 - S.V), rect(S.sb, S.cross[0], x1, S.cross[1])],
             width=x1 + S.sb)


def tail(S, xr):
    """Bottom-right descender of Ц Щ: the base bar runs past the last stem
    and drops a short tail."""
    ext = 0.55 * S.V
    tw = 0.85 * S.V
    return xr + ext, rect(xr + ext - tw, -S.dd, xr + ext, S.Hb)


def tse(S):
    x1 = S.sb + S.span
    xe, t = tail(S, x1)
    return G([stem(S, S.sb), stem(S, x1 - S.V), rect(S.sb, 0, xe, S.Hb), t],
             width=xe + 0.5 * S.sb)


def sha_parts(S):
    c = 0.82 * (S.span - 2 * S.V)        # counters a little tighter than H
    xs = [S.sb + i * (S.V + c) for i in range(3)]
    return xs, xs[-1] + S.V


def sha(S):
    xs, x1 = sha_parts(S)
    return G([stem(S, x) for x in xs] + [rect(S.sb, 0, x1, S.Hb)], width=x1 + S.sb)


def shcha(S):
    xs, x1 = sha_parts(S)
    xe, t = tail(S, x1)
    return G([stem(S, x) for x in xs] + [rect(S.sb, 0, xe, S.Hb), t],
             width=xe + 0.5 * S.sb)


def ge_lc(S):
    x1 = S.sb + 0.74 * S.span
    return G([stem(S, S.sb), rect(S.sb, S.h - S.Hb, x1, S.h)], width=x1 + 0.45 * S.sb)


def te_lc(S):
    x0 = S.tsb
    x1 = x0 + 0.98 * S.span
    cx = (x0 + x1) / 2
    return G([rect(cx - S.V / 2, 0, cx + S.V / 2, S.h), rect(x0, S.h - S.Hb, x1, S.h)],
             width=x1 + x0)


# --- Л Д: a straight diagonal left leg, a top bar and a right stem

def leg_perp(S):
    # a steep leg reads like a stem, so it sits between diagonal and stem weight
    return (S.diag + S.V) / 2


def el(S):
    x0 = 0.5 * S.sb
    x1 = x0 + 0.97 * S.span
    xt = x0 + 0.27 * (x1 - x0)           # where the leg meets the top bar
    w = hwidth(leg_perp(S), xt - x0, S.h)
    leg = poly([(x0, 0), (x0 + w, 0), (xt + w, S.h), (xt, S.h)])
    return G([leg, rect(xt, S.h - S.Hb, x1, S.h), stem(S, x1 - S.V)], width=x1 + S.sb)


def de(S):
    x0 = 0.4 * S.sb
    x1 = x0 + 1.06 * S.span
    xb = x0 + 0.35 * S.V                 # leg foot, on the base bar
    xt = x0 + 0.33 * (x1 - x0)
    w = hwidth(leg_perp(S), xt - xb, S.h)
    leg = poly([(xb, 0), (xb + w, 0), (xt + w, S.h), (xt, S.h)])
    return G([leg, rect(xt, S.h - S.Hb, x1, S.h), rect(x1 - S.V, -S.dd, x1, S.h),
              rect(x0, 0, x1, S.Hb), rect(x0, -S.dd, x0 + 0.9 * S.V, S.Hb)],
             width=x1 + x0)


# --- Ь Ъ Ы Б: a stem and a P-style bowl at the bottom

def soft_parts(S, cap, x, narrow=1.0):
    pb = cap.pbowl
    f = S.span / cap.span
    k = S.h / cap.h * (1 if S is cap else 1.05)
    th = pb.th if S is cap else S.bowl_th
    tv = pb.tv * S.V / cap.V
    xr = x + pb.xr * f * narrow
    return [stem(S, x), dbowl(xr, 0, pb.h * k, tv, th, S.B, x + S.V / 2, x + S.V / 2)], xr


def soft(S, cap):
    paths, xr = soft_parts(S, cap, S.sb)
    rsb = (cap.pwidth - cap.sb - cap.pbowl.xr) * S.sb / cap.sb
    return G(paths, width=xr + rsb)


def hard(S, cap):
    x0 = S.tsb
    x = x0 + 0.36 * S.span
    paths, xr = soft_parts(S, cap, x)
    rsb = (cap.pwidth - cap.sb - cap.pbowl.xr) * S.sb / cap.sb
    return G(paths + [rect(x0, S.h - S.Hb, x + S.V / 2, S.h)], width=xr + rsb)


def yeru(S, cap):
    paths, xr = soft_parts(S, cap, S.sb, narrow=0.9)
    x = xr + 1.2 * S.sb
    return G(paths + [stem(S, x)], width=x + S.V + S.sb)


def be_cap(m, cap, lc):
    paths, xr = soft_parts(cap, cap, cap.sb)
    return G(paths + [rect(cap.sb, cap.h - cap.Hb, cap.sb + cap.arm, cap.h)],
             width=cap.pwidth)


# --- В З: B's double bowl, with or without the stem

def bowls2(S, cap, x, xl_top, xl_mid, xl_bot):
    bb = cap.bb
    th = bb.th if S is cap else S.bowl_th
    tv = bb.tv * S.V / cap.V
    ym = bb.ym * S.h
    top = dbowl(x + bb.top_xr * S.span, ym - th / 2, S.h, tv, th, S.B, xl_top, xl_mid,
                rx=bb.top_rx * (S.h - ym + th / 2) / 2)
    bot = dbowl(x + bb.bot_xr * S.span, 0, ym + th / 2, tv, th, S.B, xl_mid, xl_bot,
                rx=bb.bot_rx * (ym + th / 2) / 2)
    return [top, bot], x + bb.bot_xr * S.span


def ve_lc(m, cap, lc):
    S = lc
    paths, xr = bowls2(S, cap, S.sb, S.sb + S.V / 2, S.sb + S.V / 2, S.sb + S.V / 2)
    return G(paths + [stem(S, S.sb)], width=xr + 0.75 * S.sb)


def ze(S, cap):
    # the bars end in flat cut terminals on the left; the middle one is short
    x = 0.15 * S.sb
    xl = 0.5 * S.sb
    xr = x + cap.bb.bot_xr * S.span
    paths, xr = bowls2(S, cap, x, xl, xl + 0.36 * (xr - xl), xl)
    return G(paths, width=xr + 0.6 * S.sb)


# --- И Й: N's diagonal, mirrored

def ii_cap(m, cap, lc):
    w = layer('N', m.id).width
    a = {an.name: an.position for an in layer('N', m.id).anchors}
    return G(mirror(contours('N', m.id), w / 2), width=w,
             anchors={'top': (w - a['top'].x, a['top'].y), 'bottom': (w - a['bottom'].x, 0)})


def nlike(lo, ro, h, v, aT, perp):
    """N built from parts: chamfered stems and a diagonal of the given
    perpendicular thickness running from top-left to bottom-right."""
    s = 0.7
    for _ in range(30):
        th = perp * math.sqrt(1 + s * s)
        s = (th + (ro - lo) - 2 * aT) / h
    up = lambda y: lo + aT + (h - y) * s       # upper edge of the diagonal
    low = lambda y: ro - aT - y * s            # lower edge
    y2 = (ro - aT - (lo + aT)) / s
    diag = poly([(ro - aT, h - y2), (lo + aT, h), (lo + aT, y2), (ro - aT, 0)])
    yc = (ro - aT - (lo + v)) / s
    left = poly([(lo + v, 0), (lo + v, yc), (lo + aT, h), (lo, h), (lo, 0)])
    right = poly([(ro - v, h), (ro - v, h - yc), (ro - aT, 0), (ro, 0), (ro, h)])
    return [left, diag, right]


def ii_lc(m, cap, lc):
    S = lc
    lo, ro = S.sb, S.sb + S.span
    paths = nlike(lo, ro, S.h, S.V, cap.naT * S.V / cap.V, cap.ndiag * S.V / cap.V)
    w = ro + S.sb
    return G(mirror(paths, w / 2), width=w,
             anchors={'top': (w / 2, S.h), 'bottom': (w / 2, 0)})


def iishort(base):
    def r(m, cap, lc):
        bl = RESULT[base][m.id]
        top = bl['anchors']['top']
        mk = {an.name: an.position for an in layer('brevecomb', m.id).anchors}['_top']
        return G(comps=[(base, (0, 0)), ('brevecomb', (top[0] - mk.x, top[1] - mk.y))],
                 width=bl['width'])
    return r


# --- Ж К

def zhe(S, arms, stemx0):
    """K's arms squeezed a little toward the stem, so Ж isn't too wide."""
    x1 = bounds(arms)[2]
    kc = stemx0 + S.V / 2
    q = 0.9
    arms = tf(arms, lambda x, y: (kc + (x - kc) * q, y))
    reach = (x1 - kc) * q
    return arms, kc, reach


def zhe_glyph(S, arms_name, mid, stem_name):
    sx0 = bounds(contours(stem_name, mid, [1]))[0]
    armsc = contours(arms_name, mid, [0])
    arms, kc, reach = zhe(S, armsc, sx0)
    rsb = layer(arms_name, mid).width - bounds(armsc)[2]
    w = 2 * (reach + rsb)
    cx = w / 2
    right = move(arms, cx - kc)
    return G(right + mirror(right, cx) + [rect(cx - S.V / 2, 0, cx + S.V / 2, S.h)], width=w)


def ka_lc(m, cap, lc):
    return G(contours('k', m.id, [0]) + [stem(lc, lc.sb)], width=layer('k', m.id).width)


# --- М (lowercase)

def em_lc(m, cap, lc):
    S, M = lc, cap.M
    t = S.V / cap.V
    lo = S.sb
    ro = lo + M.span * S.span / cap.span
    cx = (lo + ro) / 2
    aT, vw, nw = M.aT * t, M.vw * t, M.nw * t
    yV = M.yV * S.h / cap.h
    yN = yV + (M.yN - M.yV) * t
    vee = poly([(lo, S.h), (cx - vw, yV), (cx + vw, yV), (ro, S.h), (ro - aT, S.h),
                (cx + nw, yN), (cx - nw, yN), (lo + aT, S.h)])
    # chamfer the stems' inner top corners so they hide inside the diagonals
    su = (cx - nw - (lo + aT)) / (S.h - yN)
    sl = (cx - vw - lo) / (S.h - yV)
    yc = S.h - 0.5 * ((S.V - aT) / su + S.V / sl)
    left = poly([(lo, 0), (lo + S.V, 0), (lo + S.V, yc), (lo + aT, S.h), (lo, S.h)])
    right = mirror([left], cx)[0]
    return G([left, right, vee], width=ro + S.sb)


# --- У

def u_cap(m, cap, lc):
    S, V = cap, cap.Vg
    yj = 0.38 * S.h
    xl, xr = V.top_l + 0.04 * S.span, V.top_r - 0.04 * S.span
    xj = (xl + xr) / 2
    s = (xr - xl) / 2 / (S.h - yj)
    xb = xj - s * yj
    stroke = slant(xb, 0, xr, S.h, V.perp)
    arm = slant(xj, yj, xl, S.h, V.perp)
    x0 = bounds([stroke, arm])[0]
    dx = V.sb - x0
    paths = move([stroke, arm], dx)
    return G(paths, width=bounds(paths)[2] + V.rsb,
             anchors={'top': (xj + dx, S.h), 'bottom': (xb + dx, 0)})


# --- Ф

def ef_cap(m, cap, lc):
    S, R = cap, cap.ring
    rx, ry = 0.96 * R.rx, 0.37 * S.h + R.ov
    cx = R.sb + rx
    return G(ring(cx, S.h / 2, rx, ry, R.tv, 0.96 * R.th, R) +
             [rect(cx - S.V / 2, 0, cx + S.V / 2, S.h)], width=cx + rx + R.sb)


def ef_lc(m, cap, lc):
    S, mid = lc, m.id
    left = contours('d', mid, [0, 1])
    dst = contours('d', mid, [2])
    right = contours('b', mid, [0, 2])
    bst = contours('b', mid, [1])
    sx0, _, sx1, _ = bounds(dst)
    right = move(right, sx0 - bounds(bst)[0])
    # tighten both counters a little, keeping the strokes
    lo0, _, _, _ = bounds([left[0]])
    li0, _, li1, _ = bounds([left[1]])
    q = 0.14 * (li1 - li0)
    left = xmap(left, [(lo0, lo0 + q), (li0, li0 + q), (li1, li1)])
    _, _, ro1, _ = bounds([right[0]])
    ri0, _, ri1, _ = bounds([right[1]])
    right = xmap(right, [(ri0, ri0), (ri1, ri1 - q), (ro1, ro1 - q)])
    paths = left + right + [rect(sx0, S.desc, sx1, S.asc)]
    dx = S.ring.sb - bounds(paths)[0]
    paths = move(paths, dx)
    cx = (sx0 + sx1) / 2 + dx
    return G(paths, width=bounds(paths)[2] + S.ring.rsb,
             anchors={'top': (cx, S.h), 'bottom': (cx, 0)})


# --- Ч: U's bowl lifted, with a full right stem

def che(S, src, mid, narrow):
    c = contours(src, mid, [0])
    x0, y0, x1, _ = bounds(c)
    sx = [n[0] for n in c[0] if n[2] != O_]
    li, ri = sorted(set(sx))[1], sorted(set(sx))[-2]    # inner edges of the stems
    dy = 0.36 * S.h - y0
    c = tf(c, lambda x, y: (x, min(y + dy, S.h)))
    d = narrow * S.span
    c = xmap(c, [(x0, x0), (li, li), (ri, ri - d), (x1, x1 - d)])
    w = layer(src, mid).width - d
    return G(c + [rect(ri - d, 0, x1 - d, S.h)], width=w)


# --- Э: C (or c) mirrored, with a bar

def ereversed(S, src, mid, bar, start):
    w = layer(src, mid).width
    c = mirror(contours(src, mid), w / 2)
    x0, _, x1, _ = bounds(c)
    xin = x1 - S.ring.tv                 # inside of the bowl's right side
    return G(c + [rect(x0 + start * (x1 - x0), bar[0], xin + S.ring.tv / 2, bar[1])],
             width=w)


# --- Ю: stem, short bar, narrow O

def iu(S):
    R = S.ring
    rx = 0.86 * R.rx
    gap = 0.11 * S.h
    xo = S.sb + S.V + gap
    cx = xo + rx
    return G([stem(S, S.sb), rect(S.sb + S.V / 2, S.cross[0], xo + R.tv / 2, S.cross[1])] +
             ring(cx, R.cy, rx, R.ry, R.tv, R.th, R), width=cx + rx + R.rsb)


# --- Я

def ia_cap(m, cap, lc):
    w = layer('R', m.id).width
    return G(mirror(contours('R', m.id), w / 2), width=w)


def ia_lc(m, cap, lc):
    S, R = lc, cap.R
    lo = S.sb
    yb = 0.92 * R.yb * S.h
    xr = lo + R.xr * S.span
    bowl = dbowl(xr, yb, S.h, S.V, S.bowl_th, S.B, lo + S.V / 2, lo + S.V / 2,
                 rx=R.rx * (S.h - yb) / 2)
    leg = slant(lo + R.bot * S.span, 0, lo + R.top * S.span, R.ytop * S.h,
                R.perp * S.V / cap.V)
    paths = [stem(S, lo), bowl, leg]
    w = bounds(paths)[2] + R.rsb * S.sb / cap.sb
    return G(mirror(paths, w / 2), width=w)


# --- б

# The ascender is o's own bowl and one sweep out of its left side that turns
# into a flat arm, cut square on the right. It is drawn as a single outline.
# Positions across are fractions of the bowl's width, from its left.
BE = dict(
    end=0.91,                            # where the arm is cut
    arm=0.92,                            # arm thickness, of o's top stroke ...
    gap=0.70,                            # ... but no more than this of the room above the bowl
    outer=(0.64, 0.60, 0.62),            # outer sweep: turns flat at, arm handle, side handle
    inner=(0.64, 0.58, 0.60),            # inner sweep: the same three, about the same centre
)


def be_lc(m, cap, lc):
    S, R = lc, lc.ring
    bowl, counter = contours('o', m.id)
    # o's outline runs right, top, left, bottom: on-curve nodes 2, 5, 8, 11
    top, left = bowl[5][:2], bowl[8][:2]
    x0, y0 = left
    _, _, x1, oy1 = bounds([bowl])
    yt = bounds(contours('b', m.id))[3]  # ascender height, with b's overshoot
    v = min(S.V, R.tv - 2)               # stroke must stay inside the bowl's side
    yi = yt - min(BE['arm'] * R.th, BE['gap'] * (yt - oy1))
    across = lambda f: x0 + f * (x1 - x0)
    xt = across(BE['end'])

    def sweep(xs, ye, turn, ha, hs):
        """From (xs, y0), going up, to flat at height ye."""
        xm = across(turn)
        return [(xs, y0), (xs, y0 + hs * (ye - y0)), (xm - ha * (xm - xs), ye), (xm, ye)]

    outer = sweep(x0, yt, *BE['outer'])
    inner = sweep(x0 + v, yi, *BE['inner'])

    # the inner sweep leaves the bowl somewhere on its upper left quarter
    quarter = [tuple(top), tuple(bowl[6][:2]), tuple(bowl[7][:2]), tuple(left)]
    t, u = meet(quarter, inner)
    to_cross = split(quarter, t)[0]
    from_cross = split(inner, u)[1]

    off = lambda p: [p[0], p[1], O_, False]
    outline = (
        bowl[:6]
        + [off(to_cross[1]), off(to_cross[2]), [*to_cross[3], C_, False]]
        + [off(from_cross[1]), off(from_cross[2]), [*from_cross[3], C_, True]]
        + [[xt, yi, L_, False], [xt, yt, L_, False], [*outer[3], L_, True]]
        + [off(outer[2]), off(outer[1]), [x0, y0, C_, True]]
        + bowl[9:]
    )
    return G([outline, counter], width=layer('o', m.id).width)


RECIPES = [
    # name, unicode, left kern group, right kern group, recipe
    ('A-cy', '0410', 'A', 'A', comp('A')),
    ('Be-cy', '0411', 'H', None, be_cap),
    ('Ve-cy', '0412', 'H', None, comp('B')),
    ('Ge-cy', '0413', 'H', 'T', lambda m, c, l: G(contours('F', m.id, [0, 2]), width=layer('F', m.id).width)),
    ('De-cy', '0414', None, None, lambda m, c, l: de(c)),
    ('Ie-cy', '0415', 'H', 'E', comp('E')),
    ('Io-cy', '0401', 'H', 'E', copy_comps('Edieresis')),
    ('Zhe-cy', '0416', None, None, lambda m, c, l: zhe_glyph(c, 'K', m.id, 'K')),
    ('Ze-cy', '0417', None, None, lambda m, c, l: ze(c, c)),
    ('Ii-cy', '0418', 'H', 'H', ii_cap),
    ('Iishort-cy', '0419', 'H', 'H', iishort('Ii-cy')),
    ('Ka-cy', '041A', 'H', None, comp('K')),
    ('El-cy', '041B', None, 'H', lambda m, c, l: el(c)),
    ('Em-cy', '041C', 'H', 'H', comp('M')),
    ('En-cy', '041D', 'H', 'H', comp('H')),
    ('O-cy', '041E', 'O', 'O', comp('O')),
    ('Pe-cy', '041F', 'H', 'H', lambda m, c, l: pe(c)),
    ('Er-cy', '0420', 'H', None, comp('P')),
    ('Es-cy', '0421', 'O', 'C', comp('C')),
    ('Te-cy', '0422', 'T', 'T', comp('T')),
    ('U-cy', '0423', 'Y', 'Y', u_cap),
    ('Ef-cy', '0424', 'O', 'O', ef_cap),
    ('Ha-cy', '0425', None, None, comp('X')),
    ('Tse-cy', '0426', 'H', None, lambda m, c, l: tse(c)),
    ('Che-cy', '0427', None, 'H', lambda m, c, l: che(c, 'U', m.id, 0.06)),
    ('Sha-cy', '0428', 'H', 'H', lambda m, c, l: sha(c)),
    ('Shcha-cy', '0429', 'H', None, lambda m, c, l: shcha(c)),
    ('Hardsign-cy', '042A', 'T', None, lambda m, c, l: hard(c, c)),
    ('Yeru-cy', '042B', 'H', 'H', lambda m, c, l: yeru(c, c)),
    ('Softsign-cy', '042C', 'H', None, lambda m, c, l: soft(c, c)),
    ('Ereversed-cy', '042D', None, 'O', lambda m, c, l: ereversed(c, 'C', m.id, c.mbar, 0.36)),
    ('Iu-cy', '042E', 'H', 'O', lambda m, c, l: iu(c)),
    ('Ia-cy', '042F', None, 'H', ia_cap),

    ('a-cy', '0430', 'o', None, comp('a')),
    # б kerns like h on the left: its ascender must not tuck under Т Г У as o does
    ('be-cy', '0431', 'h', 'o', be_lc),
    ('ve-cy', '0432', 'n', None, ve_lc),
    ('ge-cy', '0433', 'n', None, lambda m, c, l: ge_lc(l)),
    ('de-cy', '0434', None, None, lambda m, c, l: de(l)),
    ('ie-cy', '0435', 'o', 'e', comp('e')),
    ('io-cy', '0451', 'o', 'e', copy_comps('edieresis')),
    ('zhe-cy', '0436', None, None, lambda m, c, l: zhe_glyph(l, 'k', m.id, 'n')),
    ('ze-cy', '0437', None, None, lambda m, c, l: ze(l, c)),
    ('ii-cy', '0438', 'n', 'n', ii_lc),
    ('iishort-cy', '0439', 'n', 'n', iishort('ii-cy')),
    ('ka-cy', '043A', 'n', None, ka_lc),
    ('el-cy', '043B', None, 'n', lambda m, c, l: el(l)),
    ('em-cy', '043C', 'n', 'n', em_lc),
    ('en-cy', '043D', 'n', 'n', lambda m, c, l: en(l)),
    ('o-cy', '043E', 'o', 'o', comp('o')),
    ('pe-cy', '043F', 'n', 'n', lambda m, c, l: pe(l)),
    ('er-cy', '0440', 'n', 'o', comp('p')),
    ('es-cy', '0441', 'o', 'c', comp('c')),
    ('te-cy', '0442', None, None, lambda m, c, l: te_lc(l)),
    ('u-cy', '0443', 'v', 'y', comp('y')),
    ('ef-cy', '0444', 'o', 'o', ef_lc),
    ('ha-cy', '0445', None, None, comp('x')),
    ('tse-cy', '0446', 'n', None, lambda m, c, l: tse(l)),
    ('che-cy', '0447', None, 'n', lambda m, c, l: che(l, 'u', m.id, 0.0)),
    ('sha-cy', '0448', 'n', 'n', lambda m, c, l: sha(l)),
    ('shcha-cy', '0449', 'n', None, lambda m, c, l: shcha(l)),
    ('hardsign-cy', '044A', None, None, lambda m, c, l: hard(l, c)),
    ('yeru-cy', '044B', 'n', 'n', lambda m, c, l: yeru(l, c)),
    ('softsign-cy', '044C', 'n', None, lambda m, c, l: soft(l, c)),
    ('ereversed-cy', '044D', None, 'o', lambda m, c, l: ereversed(l, 'c', m.id, l.mbar, 0.3)),
    ('iu-cy', '044E', 'n', 'o', lambda m, c, l: iu(l)),
    ('ia-cy', '044F', None, 'n', ia_lc),

    ('ie-cy.ss01', None, 'o', 'e', comp('e.ss01')),
    ('io-cy.ss01', None, 'o', 'e', copy_comps('edieresis.ss01')),
    ('numero', '2116', 'H', None, lambda m, c, l: G(
        comps=[('N', (0, 0)), ('ordmasculine', (layer('N', m.id).width - 0.35 * c.sb, 0))],
        width=layer('N', m.id).width - 0.35 * c.sb + layer('ordmasculine', m.id).width)),
]


# ---------- build ----------

names = [r[0] for r in RECIPES]
for n in names:                           # replace an earlier run's glyphs
    if font.glyphs[n] is not None:
        del font.glyphs[n]

RESULT = {}
for name, uni, lk, rk, recipe in RECIPES:
    g = GSGlyph(name)
    if uni:
        g.unicode = uni
    g.leftKerningGroup = lk
    g.rightKerningGroup = rk
    font.glyphs.append(g)
    RESULT[name] = {}
    for m in font.masters:
        cap, lc = SPEC[m.id]
        r = recipe(m, cap, lc)
        RESULT[name][m.id] = r
        ly = GSLayer()
        ly.layerId = m.id
        ly.associatedMasterId = m.id
        ly.width = round(r['width'])
        for c in r['paths']:
            p = GSPath()
            p.closed = True
            for x, y, t, s in c:
                p.nodes.append(GSNode(Point(round(x), round(y)), t, s))
            ly.paths.append(p)
        for cname, (x, y) in r['comps']:
            ly.components.append(GSComponent(cname, offset=(round(x), round(y))))
        anchors = r['anchors']
        if anchors is None and r['paths'] and not r['comps']:
            x0, _, x1, _ = bounds(r['paths'])
            h = (cap if name[0].isupper() else lc).h
            anchors = {'top': ((x0 + x1) / 2, h), 'bottom': ((x0 + x1) / 2, 0)}
        if anchors:
            r['anchors'] = anchors
            for an, (x, y) in anchors.items():
                ly.anchors.append(GSAnchor(an, Point(round(x), round(y))))
        g.layers.append(ly)

# compatibility check: same structure in every master
for name in names:
    shapes = []
    for m in font.masters:
        ly = font.glyphs[name].layers[m.id]
        shapes.append(([len(p.nodes) for p in ly.paths], [c.name for c in ly.components]))
    if any(s != shapes[0] for s in shapes):
        sys.exit('incompatible masters in ' + name)
print('added', len(names), 'glyphs')

# ---------- features and OS/2 ----------

for fp in font.featurePrefixes:
    if fp.name == 'Languagesystems' and 'cyrl' not in fp.code:
        fp.code = fp.code.replace('languagesystem latn dflt;',
                                  'languagesystem latn dflt;\nlanguagesystem cyrl dflt;')
for fe in font.features:
    if fe.name in ('ss01', 'salt') and 'ie-cy' not in fe.code:
        fe.code = fe.code.rstrip('\n') + '\nsub ie-cy by ie-cy.ss01;\nsub io-cy by io-cy.ss01;\n'
for cp in font.customParameters:
    if cp.name == 'codePageRanges' and 1251 not in cp.value:
        cp.value = list(cp.value) + [1251]
    if cp.name == 'unicodeRanges' and 9 not in cp.value:
        cp.value = list(cp.value) + [9]

font.save(OUT)
print('saved', OUT)
