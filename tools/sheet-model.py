"""A detailed model from one printed sheet with several floor plans (no layers, no scale written): תב/1844, מגרש 502 (ענת, 01.12.2026).
Usage: python3 -W ignore tools/sheet-model.py data/booklet/<tik>.json <sheet.pdf> data/booklet/<tik>-xplan-lots.json
  <xplan-lots.json> = Xplan layer 4, the lot of the building plan's TABA (outSR=4326, f=json)
How:
  - the anchor plan (a basement: its red line is the lot) is fitted to the Xplan lot by a similarity (scale, rotation, shift), started near `rotHint`.
    The sheet was printed reduced, so the scale comes from this fit and is the same for every plan on the sheet.
  - every other plan: the same scale and rotation, and a shift that lays its cores (grey: stairs and lifts, the same shafts on every floor) on the cores of the anchor.
    Fitting each plan's own red line was off by 2 m: above ground the red line is not the whole lot.
  - a floor: the union of the colour fills named in the facts (commerce, office, cores), closed by 0.5 pt, holes filled.
    A building is the part of the plan on its side of the sheet (`part`: west/east, by the middle of the plan), or the one part nearest a point
    ([fx, fy], a fraction of the plan's frame), all = the whole.
  - levels: from the sections, in the facts file, each with a source. Windows are for illustration.
Output: layers/<tik>/{model,floors,renewal,manifest}.json + drawing layers, and layers/index.json (booklet:true).
"""
import json, sys, os, math, datetime, importlib.util
import numpy as np, fitz
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union, nearest_points
from shapely.affinity import affine_transform
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); import pdf_fills as PF
spec = importlib.util.spec_from_file_location('am', os.path.join(ROOT, 'tools', 'auto-model.py')); am = importlib.util.module_from_spec(spec); spec.loader.exec_module(am)
C = json.load(open(sys.argv[1])); doc = fitz.open(sys.argv[2]); X = json.load(open(sys.argv[3]))
tik = C['tik']; out = os.path.join(ROOT, 'layers', tik); os.makedirs(out, exist_ok=True)
page = doc[C['page'] - 1]
col = {k: tuple(v) for k, v in C['colors'].items()}

# the lot (Xplan) in the app frame
F = {f['attributes']['num']: f for f in X['features']}
Gw = {k: Polygon(F[k]['geometry']['rings'][0]) for k in F}
mine = unary_union([Gw[k] for k in C['lots']]); c = mine.centroid
e0, n0 = [round(v, 2) for v in am.wgs2itm(c.y, c.x)]
loc = lambda P: Polygon([np.array(am.wgs2itm(q[1], q[0])) - [e0, n0] for q in P.exterior.coords])
T = [loc(Gw[k]) for k in C['lots']]; lotsU = unary_union(T); bd = lotsU.exterior

# red lines per plan (page units, y up)
D = page.get_drawings()
def red(rect):
    B = box(rect[0]-1, rect[1]-1, rect[2]+1, rect[3]+1); P = []
    for g in D:
        cc = g.get('color')
        if not cc or tuple(round(v, 2) for v in cc) not in (col['red'], col.get('blue')): continue   # the lot line: red, and blue where it borders the road
        r = g['rect']
        if not B.contains(box(r.x0, r.y0, r.x1, r.y1)): continue
        for it in g['items']:
            if it[0] == 'l': P += [(it[1].x, -it[1].y), (it[2].x, -it[2].y)]
            elif it[0] == 'c': P += [(q.x, -q.y) for q in it[1:]]
    P = np.array(P)
    if len(P) > 800: P = P[np.random.default_rng(0).choice(len(P), 800, replace=False)]
    return P
def sim(A, B, fixed=None):
    ca, cb = A.mean(0), B.mean(0)
    if fixed: s, R = fixed; return s, R, cb - s * R @ ca
    a, b = A - ca, B - cb; U, S, Vt = np.linalg.svd(a.T @ b); R = Vt.T @ U.T
    if np.linalg.det(R) < 0: Vt[-1] *= -1; R = Vt.T @ U.T
    s = S.sum() / (a**2).sum(); return s, R, cb - s * R @ ca
def icp(A, s, R, t, n=40, fixed=False):
    for _ in range(n):
        Xp = (s * (R @ A.T)).T + t
        Bq = np.array([nearest_points(bd, Point(x))[0].coords[0] for x in Xp])
        d = np.linalg.norm(Xp - Bq, axis=1); k = d <= np.percentile(d, 85)
        s, R, t = sim(A[k], Bq[k], (s, R) if fixed else None)
    Xp = (s * (R @ A.T)).T + t
    return s, R, t, np.array([bd.distance(Point(x)) for x in Xp])
rot = lambda a: np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
col_blue = col.pop('blue', None)
A0 = red(C['plans'][C['anchor']]['rect']); col['blue'] = col_blue; best = None
for ang in range(C.get('rotHint', 30) - 12, C.get('rotHint', 30) + 13, 2):
    s0 = math.sqrt(lotsU.area / (np.ptp(A0[:, 0]) * np.ptp(A0[:, 1])))
    R0 = rot(math.radians(ang)); t0 = np.array(lotsU.centroid.coords[0]) - s0 * R0 @ A0.mean(0)
    r = icp(A0, s0, R0, t0, 8)
    if best is None or np.median(r[3]) < np.median(best[3]): best = r
S, R, t, d = icp(A0, *best[:3], 40)
fits = {C['anchor']: (t, d)}
ar = np.array(C['plans'][C['anchor']]['rect'][:2]) * [1, -1]
PF.M = 1.0; FP = PF.polys(page, skip=())
def cores(k):   # the stair and lift cores (grey fills): the same shafts on every floor, so they register the plans to each other
    r = C['plans'][k]['rect']; B = box(r[0], -r[3], r[2], -r[1])
    return unary_union([g for f, g in FP if f == col['core'] and B.contains(g.centroid) and g.area > 0.3])
aff = lambda g, tt: affine_transform(g, [S*R[0, 0], S*R[0, 1], S*R[1, 0], S*R[1, 1], tt[0], tt[1]])
coreFit = {}
for k, p in C['plans'].items():   # in the order of the facts: a plan registers to the plan named in `regTo` (the floor below with the same cores), else the anchor
    if k == C['anchor']: continue
    t0 = t + S * R @ (ar - np.array(p['rect'][:2]) * [1, -1])   # the place of the plan on the sheet (top-left of its lot line)
    ck = cores(k)
    if ck.is_empty or ck.area * S * S < 20: fits[k] = (t0, None); continue
    rk = p.get('regTo', C['anchor']); K0 = aff(cores(rk), fits[rk][0])
    best = (-1, t0)
    for step, span in ((0.5, 4), (0.1, 0.6)):
        c0 = best[1]
        for dx in np.arange(-span, span + 1e-9, step):
            for dy in np.arange(-span, span + 1e-9, step):
                tt = c0 + [dx, dy]; ov = aff(ck, tt).intersection(K0).area
                if ov > best[0]: best = (ov, tt)
    G = aff(ck, best[1]); coreFit[k] = round(best[0] / max(1e-6, min(G.area, K0.area)), 2)
    A = red(p['rect']); dist = lambda tt: np.array([bd.distance(Point(x)) for x in (S * (R @ A.T)).T + tt])
    dk, d0 = dist(best[1]), dist(t0)
    if np.median(dk) > np.median(d0) + 1: coreFit[k] = f'{coreFit[k]}, לא נלקח: הקו האדום מתאים יותר למקום בגיליון'; fits[k] = (t0, d0)   # few cores (a roof): a wrong match
    else: fits[k] = (best[1], dk)
TRk = lambda k: (lambda g: affine_transform(g, [S*R[0, 0], S*R[0, 1], S*R[1, 0], S*R[1, 1], fits[k][0][0], fits[k][0][1]]))
georef = dict(rotation=round(math.degrees(math.atan2(R[1, 0], R[0, 0])), 2), mPerPt=round(S, 4), sheetScale=f'1:{round(S/(0.0254/72)):,}',
              median={k: (round(float(np.median(v[1])), 2) if v[1] is not None else None) for k, v in fits.items()}, against='מגרש התב"ע ב-Xplan', cores=coreFit,
              how='קו המגרש האדום במרתף מול Xplan (קנה מידה, סיבוב והזזה). שאר התוכניות באותו קנה מידה וסיבוב, ומיושרות למרתף לפי הגרעינים (חדרי מדרגות ומעליות)')
print('עיגון', georef)

# floors
dm = lambda P: [int(round(v*10)) for xy in list(P.exterior.coords)[:-1] for v in xy]
geoms = lambda g: [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 1]
def outline(k, fills, part='all', close=0.5):
    p = C['plans'][k]; r = p['rect']; B = box(r[0], -r[3], r[2], -r[1]); mid = (r[0] + r[2]) / 2
    want = {col[f] for f in fills}
    q = [g for f, g in FP if f in want and B.contains(g.centroid)]
    if not q: return Polygon()
    U = unary_union(q).buffer(close, join_style=2).buffer(-close, join_style=2)
    parts = [Polygon(g.exterior) for g in getattr(U, 'geoms', [U]) if g.area > 2]
    if part == 'west': parts = [g for g in parts if g.centroid.x < mid]
    if part == 'east': parts = [g for g in parts if g.centroid.x >= mid]
    if isinstance(part, list):   # [fx, fy]: the one part nearest this point, as a fraction of the plan's frame (left to right, top to bottom)
        pt = Point(r[0] + part[0]*(r[2]-r[0]), -(r[1] + part[1]*(r[3]-r[1])))
        parts = [min(parts, key=lambda g: g.distance(pt))] if parts and min(g.distance(pt) for g in parts) < 0.12*(r[2]-r[0]) else []
    return TRk(k)(unary_union(parts).simplify(0.08)).intersection(lotsU.buffer(2))
def openings(P, every=3.0, w=2.6):   # illustration: a window of w metres every `every` metres
    ops = []
    for g in geoms(P):
        cs = list(g.exterior.coords)
        for a, b in zip(cs[:-1], cs[1:]):
            L = math.dist(a, b)
            if L < 3: continue
            n = max(1, int(L // every)); ux, uy = (b[0]-a[0])/L, (b[1]-a[1])/L
            for i in range(n):
                m = (i + .5) * L / n; s0, e = m - w/2, m + w/2
                ops.append([int(round((a[0]+ux*s0)*10)), int(round((a[1]+uy*s0)*10)), int(round((a[0]+ux*e)*10)), int(round((a[1]+uy*e)*10))])
    return ops
plans, buildings = {}, []
def addplan(pid, k, P, use, name):
    if pid in plans: return
    g = max(geoms(P), key=lambda q: q.area)
    plans[pid] = dict(name=name, src=C['plans'][k]['src'], area=round(P.area), env=dm(g), parts=[dm(q) for q in geoms(P) if q is not g],
                      open=[] if use in ('ground', 'core') else openings(P), rail=[], balc=[], walls=[])
for b in C['buildings']:
    fl = []
    for f in b['floors']:
        P = outline(f['plan'], C['plans'][f['plan']]['fills'], b['part'])
        if P.is_empty: continue
        pid = f'{b["id"]}{f["plan"]}'; addplan(pid, f['plan'], P, f['use'], C['plans'][f['plan']]['name'])
        for r in range(f.get('repeat', 1)):
            fl.append(dict(n=len(fl), plan=pid, use=f['use'], y=round(f['y'] + r*f['h'], 2), h=f['h'],
                           name=f['name'] if f.get('repeat', 1) == 1 else f'קומה {b.get("first", 0) + len([x for x in fl if x["use"] == f["use"]])}'))
    bb = dict(id=b['id'], lot=int(C['lots'][0]), label=f'{b["label"]} · {len(fl)} קומות', src=C['source'] + '. ' + b['src'], floors=fl,
              top=b.get('top', fl[-1]['y'] + fl[-1]['h']), base=fl[0]['y'], total=len(fl), fit=dict(lot=int(C['lots'][0]), median=georef['median'][C['anchor']], how=georef['how']))
    if b.get('roof'):
        rf = b['roof']; P = outline(rf['plan'], C['plans'][rf['plan']]['fills'], rf.get('part', b['part']))
        if not P.is_empty:
            pid = f'{b["id"]}R'; plans[pid] = dict(name=rf['name'], src=rf['src'], area=round(P.area), env=dm(max(geoms(P), key=lambda q: q.area)), open=[], rail=[], balc=[], walls=[], core=[dm(q) for q in geoms(P)])
            bb['roof'] = dict(plan=pid, h=rf['h'])
    buildings.append(bb)
basement = []
for bs in C['basement']:
    P = outline(bs['plan'], C['plans'][bs['plan']]['fills'], 'all', close=1.2)
    pid = f'B{bs["plan"]}'; plans[pid] = dict(name=bs['name'], src=C['plans'][bs['plan']]['src'], area=round(P.area), env=dm(max(geoms(P), key=lambda q: q.area)), open=[], rail=[], balc=[], walls=[])
    basement.append(dict(name=bs['name'], y=bs['y'], h=bs['h'], plan=pid, src=bs['src'], area=round(P.area)))
floors = dict(tik=tik, source=C['source'], made=datetime.date.today().isoformat(), assume=C['assume'], georef=georef,
              levels=dict(zero=C['zero'], top=dict(value=max(b['top'] for b in buildings), src='החתכים')), buildings=buildings, plans=plans, basement=basement, table5=C['table5'])
json.dump(floors, open(f'{out}/floors.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# model.json: the lot, neighbours, the ground floor, paving, green from the site plan
foot = outline('ground', C['plans']['ground']['fills'])
green = unary_union([TRk('ground')(g) for f, g in FP if f == col['green'] and box(*[C['plans']['ground']['rect'][i] * (1 if i % 2 == 0 else -1) for i in (0, 3, 2, 1)]).contains(g.centroid)]).intersection(lotsU)
nb = [(k, loc(Gw[k])) for k in Gw if k not in C['lots']]
model = dict(e0=e0, n0=n0, scale=None, booklet=True, note=C['source'],
             surf=dict(wall=[['#e8e4da', dm(q)] for q in geoms(foot)], paving=[['#d9d4c8', dm(q)] for q in geoms(lotsU.difference(foot).difference(green))], green=[['#9cc27a', dm(q)] for q in geoms(green)]),
             lines=dict(plot=[dm(q) for q in T], lots=[dm(q) for k, q in nb if q.distance(lotsU) < 120]), obj={}, foot=[dm(q) for q in geoms(foot)], footLot=[int(C['lots'][0])])
model['lines']['bline'] = [plans[b['plan']]['env'] for b in basement[:1]]   # the basement line (the larger basement, -1)
pk = outline(C['basement'][0]['plan'], ['park'], 'all', close=0.3)   # the parking areas of the upper basement (the grey of the parking, with the stalls in it)
model['lines']['parking'] = [dm(q) for q in geoms(pk) if q.area > 30]
model['topic'] = {k: k for k in ('wall', 'paving', 'green', 'plot')}; model['topic']['bline'] = 'park'; model['topic']['parking'] = 'park'
b0 = lotsU.bounds; model['bbox'] = [round(b0[0]-40, 1), round(b0[1]-40, 1), round(b0[2]+40, 1), round(b0[3]+40, 1)]
json.dump(model, open(f'{out}/model.json', 'w'), separators=(',', ':'))

# renewal.json: the TABA (Xplan lot, table 5 of the horaot), the envelope = the lot up to the height of table 5
t5 = C['table5']
rn = dict(plan=C['taba'], title=C['taba'], source=f'{C["taba"]}: המגרש מ-Xplan (שכבה 4). טבלה 5 מ{t5["src"]}', sources={}, note='המעטפה: כל המגרש עד הגובה המרבי (קווי הבניין לא סומנו: קדמי 5 מ\', השאר 0). הערכה.',
          summary=dict(units=None, floorsMax=t5['floorsAbove'], heightMax=t5['height']),
          lots=[dict(lot=t5['lot'], cat='commerce', floors=t5['floorsAbove'], below=t5['floorsBelow'], height=t5['height'], lotSize=t5['area'], main=t5['main'], service=t5['serviceAbove'], coverage=t5['coverage'], setback=t5['lines']['front'])],
          parcels=[dict(lot=int(k), cat='commerce', c=F[k]['geometry']['rings'][0][:-1]) for k in C['lots']],
          massing=[dict(lot=int(k), kind='envelope', cat='commerce', base=0, top=t5['height'], c=F[k]['geometry']['rings'][0][:-1]) for k in C['lots']], demolish=[])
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
           green=sheet('green', lambda g: [g.polygon(ring(f), fill=(156, 194, 122, 235)) for c, f in model['surf']['green']]),
           park=sheet('park', lambda g: [g.line(ring(plans[b['plan']]['env']) + ring(plans[b['plan']]['env'])[:1], fill=(90, 90, 90, 255), width=4) for b in basement]))
NAMES = dict(site=f'מגרש {C["lots"][0]} (Xplan) והשכנים', build='קומת הקרקע מהגיליון', walk='שאר המגרש (הערכה)', green='גינון מתכנית ההעמדה', park='קו המרתפים (תכניות מרתף -1 ו-2)')
# findings against table 5
area = lambda pid: plans[pid]['area']
above = sum(area(f['plan']) for b in buildings for f in b['floors'])
cov = round(foot.area / t5['area'] * 100)
tall = max(buildings, key=lambda b: b['top'])
F5 = [dict(t='העיגון', sub=f'קו המגרש במרתף -2 מול Xplan: סטייה חציונית {georef["median"][C["anchor"]]} מ\'. קנה המידה של הגיליון {georef["sheetScale"]}, סיבוב {georef["rotation"]}°', st='yes', note=''),
      dict(t='טבלה 5: תכסית', sub=f'קומת הקרקע כ-{round(foot.area):,} מ"ר, כ-{cov}% מהמגרש, מול {t5["coverage"]}%', st='yes' if cov <= t5['coverage'] else 'no', note='הערכה, מהמילוי בתכנית ההעמדה'),
      dict(t='טבלה 5: גובה וקומות', sub=f'הבניין הגבוה: קרקע ו-{len(tall["floors"])-1} קומות עד +{tall["top"]} מ\', מול {t5["height"]} מ\' ו-{t5["floorsAbove"]} קומות ({t5["floorsNote"]})', st='yes' if tall['top'] <= t5['height'] else 'no', note=''),
      dict(t='טבלה 5: מרתפים', sub=f'{len(basement)} מרתפים, מול {t5["floorsBelow"]}', st='yes' if len(basement) <= t5['floorsBelow'] else 'no', note=''),
      dict(t='טבלה 5: שטח מעל הקרקע', sub=f'סכום מתארי הקומות כ-{above:,} מ"ר ברוטו (הערכה), מול {t5["main"]:,} עיקרי ו-{t5["serviceAbove"]:,} שירות ({t5["main"]+t5["serviceAbove"]:,})', st='yes' if above <= t5['main'] + t5['serviceAbove'] else 'na',
           note='ברוטו כולל קירות, ולכן גבוה מעיקרי ושירות. לבקש טבלת שטחים לפי טבלה 5'),
      dict(t='טבלה 5: קו בניין', sub=f'קדמי {t5["lines"]["front"]} מ\', אחורי וצדדיים 0. הקו לא סומן בגיליון', st='na', note='לבקש תשריט עם קווי הבניין')]
man = dict(tik=tik, title=f'{C["plan"]}, מגרש {C["lots"][0]}: מגיליון תוכנית הבינוי', source=C['source'], scale=None, w=W, h=Hh, mPerPx=mpp, cadTotal=0, unassigned=[],
           raster=True, booklet=True, siteArea=round(lotsU.area), cal=None, findings=F5,
           banner=f'מגיליון תוכנית הבינוי (וקטורי, מודפס מוקטן, {georef["sheetScale"]}): כל הקומות והמרתפים, מעוגן למגרש ב-Xplan עד כ-{max(v for v in georef["median"].values() if v is not None)} מ\'. החלונות להמחשה. אין בגיליון תוכנית פיתוח וקטורית',
           missing=['road', 'fire', 'trees', 'water', 'power', 'waste', 'bike', 'shade', 'level'],
           missingWhy='מהגיליון: כל הקומות, שני המרתפים, החתכים וטבלה 5 של התב"ע. בגיליון אין תוכנית פיתוח וקטורית (תכנית ההעמדה היא תמונה): חניה, תנועה, עצים, כיבוי ותשתיות חסרים.',
           layers=[dict(id=k, name=NAMES[k], file=k + '.webp', ink=ink[k], cad=[]) for k in NAMES if ink[k] > 0])
json.dump(man, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
idx = json.load(open(os.path.join(ROOT, 'layers', 'index.json')))
idx[tik] = dict(dir=f'layers/{tik}', title=man['title'], date=C.get('date', ''), renewal=True, raster=True, booklet=True, sheet=True)
json.dump(idx, open(os.path.join(ROOT, 'layers', 'index.json'), 'w'), ensure_ascii=False, indent=1)
print('נכתב', out, '| בניינים', [(b['id'], len(b['floors']), b['top']) for b in buildings], '| שטחים', {k: p['area'] for k, p in plans.items()}, '| קרקע', round(foot.area), cov, '%')
for f in F5: print('-', f['t'], '|', f['sub'], '|', f['st'])
