"""起動ムービーの題字（PRODUCTION PLAN）を、在庫管理アプリと同じ大きさ・行位置の
1文字ずつのSVG（intro-glyph＋intro-caret）として書き出す。
使い方: python make_intro_title.py > 出力.svg
"""
from fontTools.ttLib import TTCollection
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen

LINES = ["PRODUCTION", "PLAN"]
CAP = 40.12            # 在庫アプリの大文字の高さ
TOPS = [2696.67, 2758.32]
CENTER_X = 1612.0
TRACK = 1.6            # 字間
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"

coll = TTCollection(FONT)
font = None
for f in coll.fonts:
    names = {n.toUnicode() for n in f["name"].names if n.nameID in (2, 4)}
    if "Bold" in names or "Helvetica Neue Bold" in names:
        font = f
        break
gs = font.getGlyphSet()
cmap = font.getBestCmap()
capH = font["OS/2"].sCapHeight
s = CAP / capH

parts = []
i = 0
minx, maxx = 1e9, -1e9
for li, line in enumerate(LINES):
    widths = [gs[cmap[ord(c)]].width * s for c in line]
    total = sum(widths) + TRACK * (len(line) - 1)
    x = CENTER_X - total / 2
    base = TOPS[li] + CAP
    for c, w in zip(line, widths):
        g = gs[cmap[ord(c)]]
        pen = SVGPathPen(gs)
        g.draw(TransformPen(pen, (s, 0, 0, -s, x, base)))
        bp = BoundsPen(gs)
        g.draw(TransformPen(bp, (s, 0, 0, -s, x, base)))
        b = bp.bounds
        d = 0.75 + 0.065 * i
        parts.append(f'<path class="intro-glyph" style="animation-delay:{d:.3f}s" d="{pen.getCommands()}"/>')
        parts.append(f'<rect class="intro-caret" style="animation-delay:{d:.3f}s" x="{b[2]+1:.2f}" y="{TOPS[li]:.2f}" width="2" height="{CAP}"/>')
        minx, maxx = min(minx, b[0]), max(maxx, b[2] + 3)
        x += w + TRACK
        i += 1

pad = 18
vb = f"{minx-pad:.2f} {TOPS[0]-11:.2f} {maxx-minx+2*pad:.2f} 123.63"
print(f'<svg class="intro-title" viewBox="{vb}" fill="#f4f8ee" role="img" aria-label="PRODUCTION PLAN">' + "".join(parts) + "</svg>")
