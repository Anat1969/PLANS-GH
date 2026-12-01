# colour fills of a PDF page as shapely polygons, split into sub-shapes (a new one starts when a segment does not continue the last)
import fitz
from shapely.geometry import Polygon
from shapely.ops import unary_union
M = 0.0882   # 1:250, metres per point
def _subpaths(g):
    subs, cur, last = [], [], None
    for it in g['items']:
        if it[0] == 're':
            r = it[1]; subs.append([r.tl, r.tr, r.br, r.bl]); continue
        if it[0] == 'qu':
            q = it[1]; subs.append([q.ul, q.ur, q.lr, q.ll]); continue
        a, b = (it[1], it[2]) if it[0] == 'l' else (it[1], it[4]) if it[0] == 'c' else (None, None)
        if a is None: continue
        if last is None or abs(a.x - last.x) > 0.05 or abs(a.y - last.y) > 0.05:
            if len(cur) >= 3: subs.append(cur)
            cur = [a]
        cur.append(b); last = b
    if len(cur) >= 3: subs.append(cur)
    return subs
def polys(page, skip=((0.0, 0.24, 0.98),)):
    out = []
    for g in page.get_drawings():
        if 'f' not in g['type'] or not g.get('fill'): continue
        f = tuple(round(x, 2) for x in g['fill'])
        if f in skip or f == (1.0, 1.0, 1.0): continue
        ss = [Polygon([(p.x * M, -p.y * M) for p in s]).buffer(0) for s in _subpaths(g)]
        ss = [s for s in ss if s.area > 0.01]
        if not ss: continue
        # even-odd: a shape inside another is a hole
        ss.sort(key=lambda s: -s.area); keep = []
        for s in ss:
            host = next((k for k in keep if k.contains(s.representative_point())), None)
            if host is not None: keep[keep.index(host)] = host.difference(s)
            else: keep.append(s)
        for k in keep:
            if k.area > 0.05: out.append((f, k))
    return out
