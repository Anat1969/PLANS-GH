"""A detailed model from an architect's vector booklet (plans per floor on lot frames, no PDF layers): תב/1745, 602-605 (ענת, 01.12.2026).
Usage: python3 tools/booklet-model.py data/booklet/<tik>.json <booklet.pdf> <xplan_lots.json>
  <xplan_lots.json> = Xplan layer 4 for the TABA, outSR=4326, f=json (ags.iplan.gov.il .../Xplan/MapServer/4/query?where=pl_number='<taba>')
How:
  - the lots: the blue lot lines of the typical-floor page, polygonized, fitted to the Xplan lots of the TABA (rotation + shift; the scale is the sheet's).
    The fit is checked: IoU of every lot and the median vertex distance.
  - every floor: the union of the colour fills and the walls (blue fills) inside each lot, closed by 1 m, holes filled. Yards (greens) are left out on ground floors.
  - levels and heights: from the section, in the facts file, each with its source.
  - windows: an assumption for illustration (every 3.6 m), marked as such.
Output: layers/<tik>/{model,floors,renewal,manifest}.json + drawing layers. The plan stays in layers/index.json, now without taba:true.
"""
import json, sys, os, math, datetime, importlib.util
import numpy as np, fitz
from shapely.geometry import Polygon, LineString, Point, box, mapping
from shapely.ops import unary_union, polygonize
from shapely.affinity import affine_transform
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import pdf_fills as PF
spec = importlib.util.spec_from_file_location('am', os.path.join(ROOT, 'tools', 'auto-model.py')); am = importlib.util.module_from_spec(spec); spec.loader.exec_module(am)
C = json.load(open(sys.argv[1])); doc = fitz.open(sys.argv[2]); X = json.load(open(sys.argv[3]))
PF.M = C['scale'] * 0.0254 / 72
tik = C['tik']; out = os.path.join(ROOT, 'layers', tik); os.makedirs(out, exist_ok=True)
SKIP = {(0.0, 0.24, 0.98), (1.0, 0.0, 0.0), (0.96, 0.0, 0.0), (0.7, 0.0, 0.18)}
YARD = {(0.52, 0.8, 0.34), (0.45, 0.67, 0.25), (0.78, 1.0, 0.56)}
WALL = (0.0, 0.5, 1.0)

def page_lots(p):
    segs = []
    for g in p.get_drawings():
        c = g.get('color') or g.get('fill')
        if not c or tuple(round(x, 2) for x in c) not in ((0.0, 0.25, 1.0), (0.0, 0.24, 0.98)): continue
        for it in g['items']:
            if it[0] == 'l':
                L = LineString([(it[1].x*PF.M, -it[1].y*PF.M), (it[2].x*PF.M, -it[2].y*PF.M)])
                if L.length > 3: segs.append(L)
    return sorted([q for q in polygonize(unary_union(segs)) if q.area > 500], key=lambda q: -q.centroid.y)

# the TABA lots (Xplan) in the app frame
F = {f['attributes']['num']: f for f in X['features']}
Gw = {k: Polygon(F[k]['geometry']['rings'][0]) for k in F}
mine = unary_union([Gw[k] for k in C['lots']]); c = mine.centroid
e0, n0 = [round(v, 2) for v in am.wgs2itm(c.y, c.x)]
loc = lambda P: Polygon([np.array(am.wgs2itm(q[1], q[0])) - [e0, n0] for q in P.exterior.coords])
T = [loc(Gw[k]) for k in C['lots']]
# fit: page lots (top to bottom of the typical page) to the TABA lots, best permutation
import itertools
Pl = page_lots(doc[C['floors'][3]['page'] - 1])
def kabsch(A, B):
    a, b = np.array(A), np.array(B); ca, cb = a.mean(0), b.mean(0); U, S, Vt = np.linalg.svd((a-ca).T @ (b-cb)); R = Vt.T @ U.T
    if np.linalg.det(R) < 0: Vt[-1] *= -1; R = Vt.T @ U.T
    return R, cb - R @ ca
best = None
for perm in itertools.permutations(range(len(T))):
    R, t = kabsch([q.centroid.coords[0] for q in Pl], [T[i].centroid.coords[0] for i in perm])
    e = np.mean([np.hypot(*(R @ np.array(Pl[k].centroid.coords[0]) + t - np.array(T[perm[k]].centroid.coords[0]))) for k in range(len(T))])
    if best is None or e < best[0]: best = (e, perm, R, t)
_, perm, R, t = best
TR = lambda g: affine_transform(g, [R[0, 0], R[0, 1], R[1, 0], R[1, 1], t[0], t[1]])
lotOf = {k: C['lots'][perm[k]] for k in range(len(Pl))}
ious = [TR(Pl[k]).intersection(T[perm[k]]).area / TR(Pl[k]).union(T[perm[k]]).area for k in range(len(Pl))]
dv = sorted(T[perm[k]].exterior.distance(Point(v)) for k in range(len(Pl)) for v in TR(Pl[k]).exterior.coords)
georef = dict(rotation=round(math.degrees(math.atan2(R[1, 0], R[0, 0])), 2), iou=[round(x, 3) for x in ious], median=round(dv[len(dv)//2], 3), max=round(dv[-1], 3), against='מגרשי התב"ע ב-Xplan')
print('עיגון', georef)

dm = lambda P: [int(round(v*10)) for xy in list(P.exterior.coords)[:-1] for v in xy]
def page_outlines(pg, yard):
    ps = PF.polys(doc[pg - 1], skip=())
    res, walls = {}, {}
    for k, lot in enumerate(Pl):
        inside = [(f, q) for f, q in ps if lot.contains(q.centroid) and f not in SKIP and not (yard and f in YARD)]
        if not inside: continue
        U = unary_union([q for f, q in inside]).buffer(1.0, join_style=2).buffer(-1.0, join_style=2)
        g = max(getattr(U, 'geoms', [U]), key=lambda x: x.area)
        res[lotOf[k]] = TR(Polygon(g.exterior).simplify(0.05))
        walls[lotOf[k]] = [TR(q) for f, q in inside if f == WALL and q.area > 0.2]
    return res, walls
def openings(P, every=3.6, w=2.0):   # assumption: a window of w metres every `every` metres along each facade edge
    ops = []; cs = list(P.exterior.coords)
    for a, b in zip(cs[:-1], cs[1:]):
        L = math.dist(a, b)
        if L < 2.6: continue
        n = max(1, int(L // every)); ux, uy = (b[0]-a[0])/L, (b[1]-a[1])/L
        for i in range(n):
            m = (i + .5) * L / n; s, e = m - w/2, m + w/2
            ops.append([int(round((a[0]+ux*s)*10)), int(round((a[1]+uy*s)*10)), int(round((a[0]+ux*e)*10)), int(round((a[1]+uy*e)*10))])
    return ops

plans, floorsBy, yards = {}, {L: [] for L in C['lots']}, []
cache = {}
for i, f in enumerate(C['floors']):
    key = (f['page'], bool(f.get('yard')))
    if key not in cache: cache[key] = page_outlines(f['page'], f.get('yard'))
    outl, walls = cache[key]
    for L, P in outl.items():
        pid = f'L{L}P{f["page"]}'
        if pid not in plans:
            plans[pid] = dict(name=f['name'], src=f['src'], area=round(P.area), env=dm(P), open=[] if f['use'] == 'ground' else openings(P), rail=[], balc=[],
                              walls=[dm(q) for q in walls.get(L, []) if q.geom_type == 'Polygon'])
        for r in range(f.get('repeat', 1)):
            floorsBy[L].append(dict(n=len(floorsBy[L]), plan=pid, use=f['use'], y=round(f['y'] + r*f['h'], 2), h=f['h'], name=f['name'] if f.get('repeat', 1) == 1 else f'קומה {2 + r}'))
# roof structures
rf = C['roof']; routl, _ = page_outlines(rf['page'], False)
# yards on the ground floor (greens): green surface in the model
ps3 = PF.polys(doc[C['floors'][1]['page'] - 1], skip=())
for k, lot in enumerate(Pl):
    for f, q in ps3:
        if f in YARD and lot.contains(q.centroid) and q.area > 2: yards.append(TR(q))
buildings = []
for L in C['lots']:
    fl = floorsBy[L]
    b = dict(id=L, lot=int(L), label=f'מגרש {L} · {sum(1 for x in fl if x["y"] >= 0)} קומות', src=C['source'], floors=fl, top=C['roof']['y'] if C.get('roof') else C['top']['value'], base=fl[0]['y'], total=sum(1 for x in fl if x['y'] >= 0),
             fit=dict(lot=int(L), median=georef['median'], iou=georef['iou'][C['lots'].index(L)] if False else None, how='קווי המגרש בשרטוט מול Xplan'))
    if L in routl:
        pid = f'L{L}R'; P = routl[L]
        plans[pid] = dict(name=rf['name'], src=rf['src'], area=round(P.area), env=dm(P), open=[], rail=[], balc=[], walls=[], core=[dm(P)])
        b['roof'] = dict(plan=pid, h=rf['h'])
    buildings.append(b)
floors = dict(tik=tik, source=C['source'], made=datetime.date.today().isoformat(), assume=C['assume'], georef=georef, levels=dict(zero=C['zero'], top=C['top']),
              buildings=buildings, plans=plans)
json.dump(floors, open(f'{out}/floors.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# model.json: the lots, their neighbours, the ground floor, paving and yards
foot = [TR(Polygon(PF.polys and Polygon())) for _ in []]
ground = cache[(C['floors'][1]['page'], True)][0]
footU = unary_union(list(ground.values()))
lotsU = unary_union(T); yardU = unary_union(yards).intersection(lotsU) if yards else Polygon()
nb = [(k, loc(Gw[k])) for k in Gw if k not in C['lots']]
nb = [(k, q) for k, q in nb if q.distance(lotsU) < 120]
geoms = lambda g: [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 1]
model = dict(e0=e0, n0=n0, scale=C['scale'], booklet=True, note=C['source'],
             surf=dict(wall=[['#e8e4da', dm(q)] for q in geoms(footU)], paving=[['#d9d4c8', dm(q)] for q in geoms(lotsU.difference(footU).difference(yardU))], green=[['#9cc27a', dm(q)] for q in geoms(yardU)]),
             lines=dict(plot=[dm(q) for q in T], lots=[dm(q) for k, q in nb]), obj={}, foot=[dm(q) for q in geoms(footU)], footLot=[int(L) for L in C['lots']])
model['topic'] = {k: k for k in ('wall', 'paving', 'green', 'plot')}
bb = lotsU.bounds; model['bbox'] = [round(bb[0]-40, 1), round(bb[1]-40, 1), round(bb[2]+40, 1), round(bb[3]+40, 1)]
json.dump(model, open(f'{out}/model.json', 'w'), separators=(',', ':'))

# renewal.json: the TABA as Xplan gives it (lots and land use); the volume of table 5 stays in building-twin (no plan_models for this TABA)
CAT = lambda n: 'residential' if 'מגורים' in (n or '') else 'public' if 'ציבור' in (n or '') else 'open' if ('פתוח' in (n or '') or 'ציבורי פתוח' in (n or '')) else 'road' if 'דרך' in (n or '') else 'mixed'
rn = dict(plan=C['taba'], title=C['taba'], source=f'{C["taba"]}: מגרשים וייעוד מ-Xplan (שכבה 4), {datetime.date.today():%d.%m.%Y}', sources={}, note='אין plan_models לתב"ע הזו: רק המגרשים והייעוד, בלי נפח התב"ע',
          summary=dict(units=None, floorsMax=None, heightMax=None), lots=[], parcels=[dict(lot=int(k) if k.isdigit() else k, cat=CAT(F[k]['attributes'].get('mavat_name')), c=F[k]['geometry']['rings'][0][:-1]) for k in F], massing=[], demolish=[])
json.dump(rn, open(f'{out}/renewal.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# drawing layers
x0, y0, x1, y1 = model['bbox']; mpp = 0.12; W, Hh = int((x1-x0)/mpp), int((y1-y0)/mpp)
px = lambda x, y: ((x-x0)/mpp, (y1-y)/mpp); ring = lambda f: [px(f[i]/10, f[i+1]/10) for i in range(0, len(f), 2)]
def sheet(name, draw):
    im = Image.new('RGBA', (W, Hh), (0, 0, 0, 0)); draw(ImageDraw.Draw(im)); im.save(f'{out}/{name}.webp', quality=82)
    return round(float((np.asarray(im)[:, :, 3] > 0).mean()*100), 5)
ink = dict(site=sheet('site', lambda g: ([g.line(ring(f)+ring(f)[:1], fill=(31, 95, 208, 255), width=6) for f in model['lines']['plot']], [g.line(ring(f)+ring(f)[:1], fill=(111, 143, 216, 255), width=3) for f in model['lines']['lots']])),
           build=sheet('build', lambda g: [g.polygon(ring(f), fill=(232, 228, 218, 255), outline=(40, 40, 40, 255)) for f in model['foot']]),
           walk=sheet('walk', lambda g: [g.polygon(ring(f), fill=(217, 212, 200, 235)) for c, f in model['surf']['paving']]),
           green=sheet('green', lambda g: [g.polygon(ring(f), fill=(156, 194, 122, 235)) for c, f in model['surf']['green']]))
NAMES = dict(site='המגרשים 602-605 (Xplan) והשכנים', build='קומת הקרקע מהחוברת', walk='שאר המגרש', green='חצרות פרטיות בקומת הקרקע (מהחוברת)')
typ = [p for k, p in plans.items() if 'P8' in k]
findings = [dict(t='העיגון', sub=f'קווי המגרשים בחוברת מול Xplan: IoU {min(georef["iou"])} עד {max(georef["iou"])}, סטייה חציונית {georef["median"]} מ\'', st='yes', note='')]
man = dict(tik=tik, title=f'{C["plan"]}, מגרשים {C["lots"][0]}-{C["lots"][-1]}: מהחוברת לוועדה', source=C['source'], scale=C['scale'], w=W, h=Hh, mPerPx=mpp, cadTotal=0, unassigned=[],
           raster=True, booklet=True, siteArea=round(lotsU.area), cal=None, findings=findings,
           missing=['road', 'park', 'fire', 'trees', 'water', 'power', 'waste', 'bike', 'shade', 'level'],
           missingWhy='נבנו מהחוברת: הבניינים בכל הקומות, המגרשים והחצרות. תוכנית הפיתוח (עמ\' 2) עוד לא פורקה לשכבות: עצים, חניה, כיבוי ותשתיות בהמשך.',
           layers=[dict(id=k, name=NAMES[k], file=k + '.webp', ink=ink[k], cad=[]) for k in NAMES if ink[k] > 0])
json.dump(man, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
idx = json.load(open(os.path.join(ROOT, 'layers', 'index.json')))
idx[tik] = dict(dir=f'layers/{tik}', title=man['title'], date='04.06.2024', renewal=True, raster=True, booklet=True)
json.dump(idx, open(os.path.join(ROOT, 'layers', 'index.json'), 'w'), ensure_ascii=False, indent=1)
print('נכתב', out, '| בניינים', len(buildings), '| קומות', [len(b['floors']) for b in buildings], '| שטח טיפוסית', [p['area'] for p in typ], '| גג', [b.get('roof', {}).get('plan') for b in buildings])
