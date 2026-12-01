"""The development plan, the basement and the TABA, added to a model built by tools/booklet-model.py (ענת, 01.12.2026: "קודם את הפיתוח, את המרתף ושאר הדברים החסרים").
Usage: python3 tools/booklet-dev.py data/booklet/<tik>.json <booklet.pdf> [<taba model.json>]
  <taba model.json> = the TABA model of "מה נבנה סביבי" (public/plans/<taba>/model.json), for table 5 and the envelopes of the lots.
From the development plan (the page in dev.page), anchored like the floors (lot lines against Xplan):
  paving   the yellow hatch (dev.paving colours), closed into areas
  green    the planting hatch (dev.green colours)
  trees    the tree symbols (dev.trees colours): blobs of 2.5 m and more are trees, the diameter is the crown; smaller blobs are shrubs
  ramps    the open areas left in the lots (not building, paving, planting or yard) that reach deeper than dev.laneBand from the street lane
  lane     the rest of those areas along the street: the access lane and parking (asphalt)
  plaza    rectangles of 5 to 7 by 11 to 13 m among them. In 1745 these are the sunken entrance courts of the lower entrance (-2.70 on page 2), not fire pads:
           a size alone does not tell what a rectangle is (checked by eye, 01.12.2026). Fire pads are left as missing.
From the basement pages: the basement line (walls and parking lines, closed). From the facts file: levels, the unit mix, the reliefs asked.
Everything has a source in floors.json / manifest.json. Run after tools/booklet-model.py.
"""
import json, sys, os, math
import numpy as np, fitz
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pdf_fills as PF
import booklet_dev_lib as D
C = json.load(open(sys.argv[1])); doc = fitz.open(sys.argv[2]); TM = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None
tik = C['tik']; out = os.path.join(ROOT, 'layers', tik)
m = json.load(open(f'{out}/model.json')); fl = json.load(open(f'{out}/floors.json')); man = json.load(open(f'{out}/manifest.json'))
dv = C['dev']
ring = lambda f: Polygon([(f[i]/10, f[i+1]/10) for i in range(0, len(f), 2)]).buffer(0)
dm = lambda P: [int(round(v*10)) for xy in list(P.exterior.coords)[:-1] for v in xy]
geoms = lambda g: [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 1]
cols = lambda k: {tuple(c) for c in dv[k]}
T = [ring(f) for f in m['lines']['plot']]; lots = unary_union(T)
foot = unary_union([ring(f) for f in m['foot']]); yard = unary_union([ring(f) for c, f in m['surf'].get('green', [])])

# development plan
p = doc[dv['page'] - 1]; L, TR, err = D.georef_page(p, T)
U = unary_union(L); b = U.bounds; B = (b[0]-25, b[1]-25, b[2]+25, b[3]+25)
pav = unary_union([TR(q) for q in D.to_polys(D.stroke_mask(p, cols('paving'), B), B)])
grn = unary_union([TR(q) for q in D.to_polys(D.stroke_mask(p, cols('green'), B), B, close=0.5, minarea=2)])
blobs = D.blobs(D.stroke_mask(p, cols('trees'), B, 0.1), B)
trees = [];  shrubs = []
for x, y, d in blobs:
    q = TR(Polygon([(x-.01, y-.01), (x+.01, y-.01), (x+.01, y+.01)])).centroid
    (trees if d >= 2.5 else shrubs).append([round(q.x, 2), round(q.y, 2), round(min(d, 9), 2)])
left = lots.difference(pav).difference(grn).difference(foot).difference(yard).buffer(-0.6).buffer(0.6)
parts = geoms(left)
fire, rest = [], []
for g in parts:
    mr = g.minimum_rotated_rectangle; cs = list(mr.exterior.coords); a, c = math.dist(cs[0], cs[1]), math.dist(cs[1], cs[2])
    if 5 <= min(a, c) <= 7 and 11 <= max(a, c) <= 13 and g.area / mr.area > 0.75:
        i = 0 if a >= c else 1; ang = math.atan2(cs[i+1][1]-cs[i][1], cs[i+1][0]-cs[i][0])
        fire.append([round(mr.centroid.x, 2), round(mr.centroid.y, 2), round(max(a, c), 2), round(min(a, c), 2), round(ang, 3)])
    elif g.area > 200: rest.append(g)
lane, ramps = (None, [])
if rest:
    big = max(rest, key=lambda g: g.area); lane, ramps = D.split_lane(big, lots, dv.get('laneBand', 14))
# basement: walls and parking lines, closed, on each basement page
blines = []
for bp in C['below']:
    pb = doc[bp['page'] - 1]; Lb, TRb, eb = D.georef_page(pb, T); Ub = unary_union(Lb); bb = Ub.bounds; Bb = (bb[0]-10, bb[1]-10, bb[2]+10, bb[3]+10)
    P = D.to_polys(D.stroke_mask(pb, {tuple(c) for c in C['basement']['colours']}, Bb, 0.2), Bb, close=2.0, minarea=200)
    if P: blines.append((bp, TRb(max(P, key=lambda q: q.area))))

# into the model
S = m['surf']
S['paving'] = [['#d9d4c8', dm(q)] for q in geoms(pav.difference(foot))]
S['green'] = [['#9cc27a', dm(q)] for q in geoms(unary_union([yard, grn]).difference(foot))]
S['asphalt'] = [['#9a9a96', dm(q)] for q in geoms(lane)] if lane is not None else []
S['ramp'] = [['#77777c', dm(q)] for q in ramps]
S['firemark'] = []
S['plaza'] = [['#e9e2cf', dm(Polygon([(f[0]+math.cos(f[4])*f[2]/2*sx-math.sin(f[4])*f[3]/2*sy, f[1]+math.sin(f[4])*f[2]/2*sx+math.cos(f[4])*f[3]/2*sy) for sx, sy in ((-1,-1),(1,-1),(1,1),(-1,1))]))] for f in fire]
m['obj']['treeNew'] = trees
m['obj'].pop('fire', None)
if blines: m['lines']['bline'] = [dm(blines[0][1])]
m['topic'] = {k: k for k in list(S) + list(m['lines']) + list(m['obj'])}
json.dump(m, open(f'{out}/model.json', 'w'), separators=(',', ':'))

# floors: the basement levels under each building (the shared basement, drawn as one plan)
if blines:
    z0 = C['zero']['abs']
    for bp, P in blines:
        pid = 'B' + str(bp['page']); fl['plans'][pid] = dict(name=bp['name'], src=f'עמ\' {bp["page"]}: קירות וקווי חניה, סגורים', area=round(P.area), env=dm(P), open=[], rail=[], balc=[], walls=[])
    fl['basement'] = [dict(name=bp['name'], y=round(bp['abs'] - z0, 2), plan='B' + str(bp['page']), src=f'חתך א-א: {bp["abs"]:.2f}') for bp, P in blines]
fl['units'] = C.get('units'); fl['reliefs'] = C.get('reliefs')
json.dump(fl, open(f'{out}/floors.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# renewal.json: table 5 and the envelopes of the lots, from the TABA model of "מה נבנה סביבי"
if TM:
    rn = json.load(open(f'{out}/renewal.json'))
    keep = {int(x) for x in C['lots']}
    rn['lots'] = [dict(lot=l['lot'], cat='residential', units=l.get('units'), floors=l.get('floors_above'), below=l.get('floors_below'), height=l.get('height_m'), lotSize=l.get('lot_size'),
                       main=l.get('main_above'), coverage=l.get('coverage_pct'), plate=l.get('floor_plate_m2'), small75=l.get('small_75_min'), micro55=l.get('micro_55_min'), setback=l.get('setback_note'))
                  for l in TM['lots'] if l['lot'] in keep]
    rn['massing'] = [dict(lot=f['properties']['lot'], kind=f['properties'].get('kind', 'envelope'), cat='residential', base=f['properties'].get('base', 0), top=f['properties'].get('top'), c=f['geometry']['coordinates'][0][:-1])
                     for f in TM['massing']['features'] if f['properties'].get('lot') in keep]
    rn['summary'] = dict(units=sum(l['units'] or 0 for l in rn['lots']), floorsMax=max(l['floors'] or 0 for l in rn['lots']), heightMax=max(l['height'] or 0 for l in rn['lots']))
    rn['source'] = f'{C["taba"]}: מגרשים מ-Xplan; טבלה 5 והמעטפות מ"מה נבנה סביבי" ({TM["sources"].get("table5", "")}; {TM["sources"].get("envelopes", "")})'
    rn['note'] = 'טבלה 5 של התב"ע, לפי מגרש. המעטפות מקובץ ה-KML של תכנון זמין.'
    json.dump(rn, open(f'{out}/renewal.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# drawing layers for everything in the model now (north up, same frame as tools/booklet-model.py)
from PIL import Image, ImageDraw
x0, y0, x1, y1 = m['bbox']; mpp = man['mPerPx']; W, Hh = man['w'], man['h']
px = lambda x, y: ((x-x0)/mpp, (y1-y)/mpp); rg = lambda f: [px(f[i]/10, f[i+1]/10) for i in range(0, len(f), 2)]
def sheet(name, draw):
    im = Image.new('RGBA', (W, Hh), (0, 0, 0, 0)); draw(ImageDraw.Draw(im)); im.save(f'{out}/{name}.webp', quality=82)
    return round(float((np.asarray(im)[:, :, 3] > 0).mean()*100), 5)
circ = lambda g, x, y, r, c: g.ellipse([px(x-r, y+r), px(x+r, y-r)], outline=c, width=3)
def firebox(g, f):
    cx, cy, l, w, a = f; dx, dy = math.cos(a)*l/2, math.sin(a)*l/2; ex, ey = -math.sin(a)*w/2, math.cos(a)*w/2
    pts = [px(cx-dx-ex, cy-dy-ey), px(cx+dx-ex, cy+dy-ey), px(cx+dx+ex, cy+dy+ey), px(cx-dx+ex, cy-dy+ey)]
    g.polygon(pts, outline=(200, 32, 42, 255), width=4); g.line([pts[0], pts[2]], fill=(200, 32, 42, 255), width=3); g.line([pts[1], pts[3]], fill=(200, 32, 42, 255), width=3)
ink = dict(walk=sheet('walk', lambda g: [g.polygon(rg(f), fill=(217, 212, 200, 235)) for c, f in S['paving']]),
           shade=sheet('shade', lambda g: [g.polygon(rg(f), fill=(233, 226, 207, 255), outline=(120, 110, 90, 255)) for c, f in S['plaza']]),
           green=sheet('green', lambda g: [g.polygon(rg(f), fill=(156, 194, 122, 235)) for c, f in S['green']]),
           road=sheet('road', lambda g: [g.polygon(rg(f), fill=(154, 154, 150, 235)) for c, f in S['asphalt']]),
           park=sheet('park', lambda g: ([g.polygon(rg(f), fill=(119, 119, 124, 235)) for c, f in S['ramp']], [g.line(rg(f) + rg(f)[:1], fill=(60, 60, 200, 255), width=3) for f in m['lines'].get('bline', [])])),
                      trees=sheet('trees', lambda g: [circ(g, x, y, d/2, (60, 140, 50, 255)) for x, y, d in trees]))
NAMES = dict(walk='ריצוף (עמ\' 2)', shade='רחבות הכניסה התחתונה -2.70 (עמ\' 2)', green='גינון וחצרות (עמ\' 2 ו-3)', road='רצועת הגישה והחניה (הערכה)', park='רמפות לחניון וקו המרתף (עמ\' 2, 5)', trees='עצים (עמ\' 2)')
keep = [l for l in man['layers'] if l['id'] not in NAMES and l['id'] != 'fire']
man['layers'] = keep + [dict(id=k, name=NAMES[k], file=k + '.webp', ink=ink[k], cad=[]) for k in NAMES if ink[k] > 0]

# findings: the booklet against table 5, with sources
F = [x for x in man.get('findings', []) if x['t'] == 'העיגון']
F.append(dict(t='תוכנית הפיתוח', sub=f'עמ\' {dv["page"]}: {len(trees)} עצים, {len(shrubs)} שיחים, ריצוף כ-{round(pav.intersection(lots).area):,} מ"ר, גינון כ-{round(grn.intersection(lots).area):,} מ"ר, {len(ramps)} רמפות לחניון, {len(fire)} רחבות כניסה תחתונה (-2.70). רחבות כיבוי לא סומנו בתוכנית. עיגון הדף {err:.2f} מ\'', st='yes', note=''))
if TM and C.get('units'):
    U5 = C['units']; t5 = {int(l['lot']): l for l in TM['lots']}
    for L_ in C['lots']:
        l = t5[int(L_)]; u = U5['perLot']
        small = sum(r['n'] for r in u['types'] if r['main'] <= 75); micro = sum(r['n'] for r in u['types'] if r['main'] <= 55)
        F.append(dict(t=f'מגרש {L_}: דירות ושטח', sub=f'{u["total"]} יח"ד מול {l["units"]} בטבלה 5; עיקרי {u["main"]:,} מ"ר מול {l["main_above"]:,.0f}', st='yes' if u['total'] <= l['units'] and u['main'] <= l['main_above'] else 'no', note=''))
        F.append(dict(t=f'מגרש {L_}: דירות קטנות', sub=f'עד 75 מ"ר: {small} (נדרש לפחות {l["small_75_min"]}); עד 55 מ"ר: {micro} (נדרש לפחות {l["micro_55_min"]})',
                      st='yes' if small >= l['small_75_min'] and micro >= l['micro_55_min'] else 'no',
                      note='' if micro >= l['micro_55_min'] else f'להוסיף {l["micro_55_min"] - micro} דירות של עד 55 מ"ר, או להראות את מקור הדרישה בהוראות (טבלה 5, עמ\' 13 עד 16)'))
    lv = C['top']; F.append(dict(t='קומות וגובה', sub=f'15 קומות מעל הקרקע, גג +51.00 וראש מבנה הגג +{lv["value"]:.2f} (חתך א-א, עמ\' 15); בטבלה 5: {t5[int(C["lots"][0])]["floors_above"]} קומות ו-{t5[int(C["lots"][0])]["height_m"]:.0f} מ\'', st='yes', note='מבנה הגג עד +55.60: לבדוק מול ההוראות אם מעל הגובה המרבי מותר מבנה גג'))
    F.append(dict(t='מרתפים', sub=f'2 קומות מרתף ({", ".join(b["name"] for b in C["below"])}), בטבלה 5: {t5[int(C["lots"][0])]["floors_below"]}', st='yes', note=''))
for r in C.get('reliefs', []):
    F.append(dict(t='הקלה מבוקשת', sub=r['text'] + f' ({r["src"]})', st='na', note='להחלטת הוועדה'))
man['findings'] = F
man['missing'] = ['water', 'power', 'waste', 'bike', 'level'] + ['fire'] + [k for k in ('road', 'park', 'trees') if not ink.get(k)]
man['banner'] = "מהחוברת לוועדה (שרטוט וקטורי, 1:250): כל הקומות, מעוגן לקווי המגרש ב-Xplan. החלונות להמחשה. הפיתוח והמרתף מעמ' 2, 5 ו-6. בחוברת אין מים, חשמל, אשפה ורחבות כיבוי"
man['missingWhy'] = 'מהחוברת: הבניינים בכל הקומות, תוכנית הפיתוח (ריצוף, גינון, עצים, רמפות, רחבות הכניסה ורצועת החניה), המרתף, התמהיל וטבלה 5. חסרים: מים, ביוב, חשמל, אשפה, אופניים, מפלסים ורחבות כיבוי, שאינם בשכבות של החוברת.'
json.dump(man, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
print('עצים', len(trees), 'שיחים', len(shrubs), 'ריצוף', round(pav.area), 'גינון', round(grn.area), 'רמפות', [round(r.area) for r in ramps], 'נתיב', round(lane.area) if lane is not None else 0, 'רחבות כניסה', len(fire), 'מרתף', [round(P.area) for bp, P in blines])
for f in F: print('-', f['t'], '|', f['sub'], '|', f['st'])
