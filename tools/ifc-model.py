"""Completes the model of a building plan that arrived as an IFC (BIM) model, so it opens like every other plan (ענת, 01.12.2026, תב/2002).

Usage: python3 -I tools/ifc-model.py <tik> "<taba>" <lot>
Input:  layers/<tik>/floors.json  (from the IFC: the outline of every storey, made in the session; e0/n0 in layers/<tik>/model.json)
        plan_models of the TABA (read only, the same copy as tools/auto-model.py)
Output: layers/<tik>/renewal.json  the TABA (what is allowed), as in every other plan
        layers/<tik>/model.json    the lot and its neighbours, the building lines (the envelope of the lot), the ground floor of the IFC as a building,
                                   paving in the rest of the lot, the open-space lots around as green. No development plan: nothing else is invented.
        layers/<tik>/manifest.json + *.webp   drawing layers, drawn from the geometry (north up)
An IFC without coordinates is placed by an estimate (floors.json assume.location). The manifest says so, and lists what is missing.
"""
import json, os, sys, math, importlib.util
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon
from shapely.ops import unary_union

tik, taba, lot = sys.argv[1], sys.argv[2], int(sys.argv[3])
out = f'layers/{tik}'
spec = importlib.util.spec_from_file_location('am', 'tools/auto-model.py'); am = importlib.util.module_from_spec(spec); spec.loader.exec_module(am)

fl = json.load(open(f'{out}/floors.json'))
old = json.load(open(f'{out}/model.json'))
e0, n0 = old['e0'], old['n0']
rn = am.taba(taba)
if not rn: sys.exit('אין plan_models לתב"ע ' + taba)
rn['source'] = f'{rn["plan"]}, עותק מ"מה נבנה סביבי" (plan_models). {rn["source"].split(". ", 1)[-1]}'
cat = {p['lot']: p['cat'] for p in rn['parcels']}
for m in rn['massing']:   # a volume with no land use (the park lots of תמל/1062): the land use of its lot
    if not m.get('cat'): m['cat'] = cat.get(m['lot'], 'open')
rn['note'] = 'הנפח הוא הערכה: שטח הקומה הוא השטח מעל הקרקע בטבלה 5 חלקי מספר הקומות, בתוך קווי הבניין. לא תכנון הבינוי.'

loc = lambda c: Polygon([np.array(am.wgs2itm(q[1], q[0])) - [e0, n0] for q in c]).buffer(0)
dm = lambda p: [int(round(v*10)) for xy in list(p.exterior.coords)[:-1] for v in xy]
parcels = {p['lot']: loc(p['c']) for p in rn['parcels']}
L = parcels[lot]
near = {k: v for k, v in parcels.items() if v.distance(L) < 120}
env = next((loc(m['c']) for m in rn['massing'] if m['lot'] == lot and m['kind'] == 'envelope'), None)

# the ground floor of the IFC (P0) is the building at ground level
p0 = fl['plans']['P0']['env']
p0 = json.loads(p0) if isinstance(p0, str) else p0
foot = Polygon([(p0[i]/10, p0[i+1]/10) for i in range(0, len(p0), 2)]).buffer(0)
pave = L.difference(foot)
green = unary_union([v for k, v in near.items() if k != lot and next((p['cat'] for p in rn['parcels'] if p['lot'] == k), '') == 'open'])
geoms = lambda g: [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 2]

model = dict(e0=e0, n0=n0, scale=None, note=old.get('note'), ifc=True,
             surf=dict(wall=[['#e8e4da', dm(foot)]], paving=[['#d9d4c8', dm(q)] for q in geoms(pave)], green=[['#b9cf9a', dm(q)] for q in geoms(green)]),
             lines=dict(plot=[dm(L)], lots=[dm(v) for k, v in near.items() if k != lot], bldline=[dm(env)] if env is not None else []),
             obj={}, foot=[dm(foot)], footLot=[lot])
model['topic'] = {k: k for k in ('wall', 'paving', 'green', 'plot', 'bldline')}
xs = [v/10 for f in model['lines']['plot'] for v in f[0::2]]; ys = [v/10 for f in model['lines']['plot'] for v in f[1::2]]
model['bbox'] = [round(min(xs)-40, 1), round(min(ys)-40, 1), round(max(xs)+40, 1), round(max(ys)+40, 1)]
json.dump(model, open(f'{out}/model.json', 'w'), separators=(',', ':'))
for b in fl['buildings']:   # the lot the building was fitted to (shape fit of the parking floor, an estimate: no median, it is not anchored to lines)
    b['fit'] = dict(lot=lot, median=None, iou=b.get('fit', {}).get('iou', 0.72), how=fl['assume']['location'])
json.dump(fl, open(f'{out}/floors.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump(rn, open(f'{out}/renewal.json', 'w'), ensure_ascii=False, separators=(',', ':'))

# drawing layers, north up
x0, y0, x1, y1 = model['bbox']; mpp = 0.12; W, Hh = int((x1-x0)/mpp), int((y1-y0)/mpp)
px = lambda x, y: ((x-x0)/mpp, (y1-y)/mpp)
ring = lambda f: [px(f[i]/10, f[i+1]/10) for i in range(0, len(f), 2)]
def sheet(name, draw):
    im = Image.new('RGBA', (W, Hh), (0, 0, 0, 0)); draw(ImageDraw.Draw(im)); im.save(f'{out}/{name}.webp', quality=82)
    return round(float((np.asarray(im)[:, :, 3] > 0).mean()*100), 2)
ink = {}
ink['site'] = sheet('site', lambda g: ([g.line(ring(f) + ring(f)[:1], fill=(31, 95, 208, 255), width=6) for f in model['lines']['plot']],
                                     [g.line(ring(f) + ring(f)[:1], fill=(111, 143, 216, 255), width=3) for f in model['lines']['lots']],
                                     [g.line(ring(f) + ring(f)[:1], fill=(170, 0, 0, 255), width=3) for f in model['lines']['bldline']]))
ink['build'] = sheet('build', lambda g: [g.polygon(ring(f), fill=(232, 228, 218, 255), outline=(40, 40, 40, 255)) for f in model['foot']])
ink['walk'] = sheet('walk', lambda g: [g.polygon(ring(f), fill=(217, 212, 200, 235)) for c, f in model['surf']['paving']])
ink['green'] = sheet('green', lambda g: [g.polygon(ring(f), fill=(185, 207, 154, 235)) for c, f in model['surf']['green']])
NAMES = dict(site='מגרש 19, המגרשים השכנים וקו הבניין (התב"ע)', build='קומת הקרקע מהמודל (IFC)', walk='שאר המגרש (ריצוף, הערכה)', green='שצ"פ סמוכים (התב"ע)')
Lr = next((l for l in rn['lots'] if l['lot'] == lot), {})
gross = sum(p['area'] for p in fl['plans'].values() if isinstance(p.get('area'), (int, float)))   # every storey above ground, the outline of the walls (gross, an estimate)
FINDINGS = [dict(t=f'מגרש {lot}: שטח מעל הקרקע', sub=f'סכום מתארי הקומות במודל כ-{gross:,} מ"ר (ברוטו, הערכה), מול {Lr.get("main", 0):,} מ"ר עיקרי בטבלה 5', st='na',
                 note='לצרף טבלת שטחים לפי טבלה 5: עיקרי, שירות ומרפסות, מעל ומתחת לקרקע')]
for f in fl.get('findings', []): FINDINGS.append(f)
missing = ['road', 'park', 'fire', 'trees', 'water', 'power', 'waste', 'bike', 'shade', 'level']
man = dict(tik=tik, title=f'מגרש {lot}, {rn["plan"]}: מודל BIM', source=fl['source'], scale=None, w=W, h=Hh, mPerPx=mpp, cadTotal=0, unassigned=[],
           raster=True, ifc=True, siteArea=round(L.area), cal=None, findings=FINDINGS, missing=missing,
           missingWhy='התקבל רק מודל הבניין (IFC). אין תוכנית פיתוח: חניה, תנועה, עצים, כיבוי, תשתיות ומפלסים חסרים, ונדרשים מהאדריכל (הטופס לאדריכל, סעיף 9).',
           layers=[dict(id=k, name=NAMES[k], file=k + '.webp', ink=ink[k], cad=[]) for k in NAMES if ink[k] > 0])
json.dump(man, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
print('נכתב', out, '| מגרש', round(L.area), 'מ"ר | קרקע', round(foot.area), '| בתוך המגרש', round(foot.intersection(L).area/foot.area*100), '% | קו בניין', bool(env), '| שכנים', len(near)-1)
