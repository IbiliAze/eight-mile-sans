"""Add the Azerbaijani manat sign ₼ (U+20BC) to Eight Mile Sans.

Run it on the output of add_cyrillic.py (it can write over its input):

    python3 add_manat.py EightMileSans.glyphs EightMileSans.glyphs

The sign is an arch on two legs with a stroke up its middle to cap height. Per
master it takes its size from zero, so it sits with the figures of a price, its
curves from O, and its stroke from l, thinned where three strokes would close
the counters. Running it again replaces the glyph it made before.

Usage: python3 add_manat.py <in.glyphs> <out.glyphs>
"""
import sys

import glyphsLib
from glyphsLib.classes import GSGlyph, GSLayer, GSNode, GSPath
from glyphsLib.types import Point

SRC, OUT = sys.argv[1], sys.argv[2]
font = glyphsLib.GSFont(SRC)

NAME = 'manat'
WIDE = 1.06       # ink width, of zero's
ARCH = 0.84       # top of the arch, of cap height (the overshoot comes on top)
STROKE = 0.225    # a stroke is no heavier than this much of the ink width


def points(name, mid, path):
    return [(n.position.x, n.position.y) for n in font.glyphs[name].layers[mid].paths[path].nodes]


def box(pts):
    xs, ys = zip(*pts)
    return min(xs), min(ys), max(xs), max(ys)


def draw(m):
    """The two paths and the advance width for one master. A node is (x, y, type, smooth)."""
    mid, cap = m.id, m.capHeight

    # O: how round its curves are, its overshoot and the thickness of its top
    outer, inner = points('O', mid, 0), points('O', mid, 1)
    _, oy0, _, oy1 = box(outer)
    _, iy0, _, iy1 = box(inner)
    ring = font.glyphs['O'].layers[mid].paths[0].nodes
    # on-curve nodes of an O run right, top, left, bottom: 2, 5, 8, 11
    k = (ring[5].position.x - ring[6].position.x) / (ring[5].position.x - ring[8].position.x)

    zx0, _, zx1, _ = box(points('zero', mid, 0))
    wide = WIDE * (zx1 - zx0)
    lx0, _, lx1, _ = box(points('l', mid, 0))
    s = round(min(lx1 - lx0, STROKE * wide))
    th = min(oy1 - iy1, s)

    sb = zx0
    x0, x1 = sb, sb + wide
    cx = (x0 + x1) / 2
    top = ARCH * cap - oy0                       # oy0 is negative: the overshoot
    ys = top - (x1 - x0) / 2 * (oy1 - oy0) / (box(outer)[2] - box(outer)[0])

    def arc(ax, ay, bx, by, up):
        """Quarter curve from (ax, ay) to (bx, by): leaving upright when `up`, else level."""
        c1 = (ax, ay + k * (by - ay)) if up else (ax + k * (bx - ax), ay)
        c2 = (bx - k * (bx - ax), by) if up else (bx, by - k * (by - ay))
        return [(*c1, 'offcurve', False), (*c2, 'offcurve', False), (bx, by, 'curve', True)]

    arch = (
        [(x1, 0, 'line', False), (x1, ys, 'line', True)]
        + arc(x1, ys, cx, top, True)
        + arc(cx, top, x0, ys, False)
        + [(x0, 0, 'line', False), (x0 + s, 0, 'line', False), (x0 + s, ys, 'line', True)]
        + arc(x0 + s, ys, cx, top - th, True)
        + arc(cx, top - th, x1 - s, ys, False)
        + [(x1 - s, 0, 'line', False)]
    )
    stem = [(cx + s / 2, 0, 'line', False), (cx + s / 2, cap, 'line', False),
            (cx - s / 2, cap, 'line', False), (cx - s / 2, 0, 'line', False)]
    return [arch, stem], x1 + sb


if font.glyphs[NAME] is not None:                # replace an earlier run's glyph
    del font.glyphs[NAME]

g = GSGlyph(NAME)
g.unicode = '20BC'
g.category, g.subCategory = 'Symbol', 'Currency'
font.glyphs.append(g)
for m in font.masters:
    paths, width = draw(m)
    layer = GSLayer()
    layer.layerId = layer.associatedMasterId = m.id
    layer.width = round(width)
    for nodes in paths:
        p = GSPath()
        p.closed = True
        for x, y, kind, smooth in nodes:
            p.nodes.append(GSNode(Point(round(x), round(y)), kind, smooth))
        layer.paths.append(p)
    g.layers.append(layer)

for cp in font.customParameters:
    if cp.name == 'unicodeRanges' and 33 not in cp.value:    # Currency Symbols
        cp.value = list(cp.value) + [33]

font.save(OUT)
print('added', NAME, 'and saved', OUT)
