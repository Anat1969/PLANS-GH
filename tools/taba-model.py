"""A model for every building plan that has no drawing from the architect yet (ענת, 01.12.2026: "תעשה את אותו דבר לכל התוכניות בינוי שאין להם מודל").
Each plan then opens in its model, with the opinion fields beside it, like 1887, 1913 and 2002.

Usage: python3 -I tools/taba-model.py [<tik> ...]      (no tik: every plan in data/building-twin.json without a model)
Input:  data/building-twin.json   the lots of each plan (geometry) and, where known, the TABA volumes of those lots or a table-5 estimate
        plan_models of the TABA    (read only, as tools/auto-model.py): renewal.json, the neighbouring lots and the building lines
        data/taba-volumes.json     volumes of old TABAs that have no plan_models (marina, Riviera, lot 18, public lots)
Output: layers/<tik>/{model,floors,renewal,manifest}.json + drawing layers, and an entry in layers/index.json (taba:true)
Everything here is the TABA, not the building plan: the volume is the lot by coverage up to the allowed height. An estimate, and every screen says so.
A file number used by two different plans (1754) is not overwritten: the second plan gets the key tb<plan number> (layers/tb1736), which plans-layers.js planSetKey() finds.
"""
import json, os, sys, math, datetime, importlib.util
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon, MultiPolygon, shape, Point
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('am', os.path.join(ROOT, 'tools', 'auto-model.py')); am = importlib.util.module_from_spec(spec); spec.loader.exec_module(am)
BT = json.load(open(os.path.join(ROOT, 'data', 'building-twin.json')))['plans']
TV = json.load(open(os.path.join(ROOT, 'data', 'taba-volumes.json')))
STOREY = 3.3   # floor height for a volume without a floor count (estimate)
CAT_USE = dict(residential='res', mixed='res', commerce='work', public='public', hotel='work', employment='work')
RN = {}

def taba(t):
    if t not in RN: RN[t] = am.taba(t)
    return RN[t]

def tv_feats():   # taba-volumes: [planIndex, stage, cat, base, top, flat] in degrees = origin + v*scale
    o, k = TV['origin'], TV['scale']
    for f in TV['features']:
        fl = f[5]; yield dict(taba=TV['plans'][f[0]], cat=f[2], base=f[3], top=f[4], r=[[o[0] + fl[i]*k, o[1] + fl[i+1]*k] for i in range(0, len(fl), 2)])

def build(rec, out):
    tik, num, tb = str(rec['tik']), rec['plan_number'], rec.get('taba')
    geom = shape(rec['geometry']).buffer(0)
    rn = taba(tb) if tb else None
    # the local frame: the app's projection (the same one as every other model)
    c = geom.centroid; e0, n0 = [round(v, 2) for v in am.wgs2itm(c.y, c.x)]
    loc = lambda ring: Polygon([np.array(am.wgs2itm(q[1], q[0])) - [e0, n0] for q in ring]).buffer(0)
    lots = [loc(list(p.exterior.coords)) for p in getattr(geom, 'geoms', [geom])]
    plotU = unary_union(lots)
    # volumes, in order of precision: TABA volumes of the lots, a table-5 estimate, the TABA volumes inside the plan, the old-TABA volumes
    vols, vsrc = [], None
    for v in rec.get('volumes') or []: vols.append(dict(lot=v.get('lot'), cat=v.get('cat'), base=v['base'], top=v['top'], r=v['r'])); vsrc = 'נפחי התב"ע במגרשים (plan_models)'
    if not vols:
        for v in rec.get('estimate') or []: vols.append(dict(lot=v.get('lot'), cat=v.get('cat'), base=v['base'], top=v['top'], floors=v.get('floors'), r=v['r'])); vsrc = 'הערכה מטבלה 5: המגרש לפי התכסית, עד הגובה המרבי'
    if not vols and rn:
        for m in rn['massing']:
            if m['kind'] in ('tower', 'podium') and geom.contains(Point(*np.mean(m['c'], axis=0))): vols.append(dict(lot=m['lot'], cat=m.get('cat'), base=m['base'], top=m['top'], r=m['c']))
        if vols: vsrc = 'נפחי התב"ע בתחום התוכנית (plan_models)'
    if not vols:
        for v in tv_feats():
            if geom.buffer(0.00002).contains(Point(*np.mean(v['r'], axis=0))): vols.append(v)
        if vols: vsrc = 'נפחי התב"ע לפי טבלת הזכויות (data/taba-volumes.json, הערכה)'
    if rn:
        num_ = lambda v: int(v) if isinstance(v, str) and v.isdigit() else v   # תמל/2022: lot numbers as text in the parcels, as numbers in the volumes
        for k in ('parcels', 'lots', 'massing'):
            for x in rn.get(k) or []: x['lot'] = num_(x.get('lot'))
        for m in rn['massing']:
            if not m.get('cat'): m['cat'] = next((p['cat'] for p in rn['parcels'] if p['lot'] == m['lot']), 'open')
        rn['source'] = f'{rn["plan"]}, עותק מ"מה נבנה סביבי" (plan_models)'
        rn['note'] = 'הנפח הוא הערכה: שטח הקומה הוא השטח מעל הקרקע בטבלה 5 חלקי מספר הקומות, בתוך קווי הבניין. לא תכנון הבינוי.'
    # floors.json: one building per volume, a storey every 3.3 m (or the table-5 floor count), bare (no openings: there is no drawing)
    plans, buildings, foot = {}, [], []
    for i, v in enumerate(vols):
        P = loc(v['r'])
        if P.is_empty or P.area < 4: continue
        P = max(getattr(P, 'geoms', [P]), key=lambda q: q.area) if P.geom_type != 'Polygon' else P
        h = v['top'] - v['base']; n = max(1, int(v.get('floors') or round(h / STOREY))); fh = h / n
        pid = f'V{i}'; env = [int(round(t*10)) for xy in list(P.exterior.coords)[:-1] for t in xy]
        plans[pid] = dict(name=f'מגרש {v.get("lot") or "?"}', src='התב"ע (הערכה)', area=round(P.area), env=env, open=[], rail=[], balc=[], walls=[])
        use = CAT_USE.get(v.get('cat') or '', 'res')
        buildings.append(dict(id=f'{v.get("lot") or i}-{i}', lot=v.get('lot'), label=f'מגרש {v.get("lot") or "?"} · {n} קומות (הערכה)', src=vsrc,
                              floors=[dict(n=k, plan=pid, use='ground' if k == 0 and v['base'] == 0 else use, y=round(v['base'] + k*fh, 2), h=round(fh, 2), bare=True) for k in range(n)],
                              top=round(v['top'], 1), base=v['base'], total=n, fit=dict(lot=v.get('lot'), median=None, how='התב"ע')))
        if v['base'] == 0: foot.append(P)
    floors = dict(tik=tik, source=f'{num}: אין עדיין שרטוט מהאדריכל. הנפח מהתב"ע {tb or ""} ({vsrc or "אין נפח"})', made=datetime.date.today().isoformat(),
                  assume=dict(volume='הערכה: הנפח הוא מה שהתב"ע מתירה, לא התכנון של תוכנית הבינוי', storey=f'קומה של {STOREY} מ\', כשאין מספר קומות'), estimate=True,
                  buildings=buildings, plans=plans)
    footU = unary_union(foot) if foot else Polygon()
    dm = lambda p: [int(round(v*10)) for xy in list(p.exterior.coords)[:-1] for v in xy]
    geoms = lambda g: [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 2]
    near_parcels = [p for p in (rn['parcels'] if rn else [])]
    nl = [(p, loc(p['c'])) for p in near_parcels]; nl = [(p, q) for p, q in nl if q.distance(plotU) < 120 and q.symmetric_difference(plotU).area > 5]
    env = [loc(m['c']) for m in (rn['massing'] if rn else []) if m['kind'] == 'envelope' and plotU.buffer(1).contains(loc(m['c']).centroid)]
    from shapely.geometry import box
    bb = plotU.bounds; frame = box(bb[0]-40, bb[1]-40, bb[2]+40, bb[3]+40)   # the drawing frame: what is outside it is not drawn, and not counted
    green = (unary_union([q for p, q in nl if p['cat'] == 'open']) if nl else Polygon()).intersection(frame)
    model = dict(e0=e0, n0=n0, scale=None, taba=True, note=floors['source'],
                 surf=dict(wall=[['#e8e4da', dm(q)] for q in geoms(footU)], paving=[['#d9d4c8', dm(q)] for q in geoms(plotU.difference(footU))], green=[['#b9cf9a', dm(q)] for q in geoms(green.difference(plotU))]),
                 lines=dict(plot=[dm(q) for q in geoms(plotU)], lots=[dm(q) for p, q in nl], bldline=[dm(q) for q in geoms(unary_union(env))] if env else []),
                 obj={}, foot=[dm(q) for q in geoms(footU)], footLot=[b['lot'] for b in buildings])
    model['topic'] = {k: k for k in ('wall', 'paving', 'green', 'plot', 'bldline')}
    b = plotU.bounds; model['bbox'] = [round(b[0]-40, 1), round(b[1]-40, 1), round(b[2]+40, 1), round(b[3]+40, 1)]
    os.makedirs(out, exist_ok=True)
    json.dump(model, open(f'{out}/model.json', 'w'), separators=(',', ':'))
    json.dump(floors, open(f'{out}/floors.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    if rn: json.dump(rn, open(f'{out}/renewal.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    elif os.path.exists(f'{out}/renewal.json'): os.remove(f'{out}/renewal.json')
    # drawing layers
    x0, y0, x1, y1 = model['bbox']; mpp = max(0.12, (x1 - x0) / 4000); W, Hh = int((x1-x0)/mpp), int((y1-y0)/mpp)
    px = lambda x, y: ((x-x0)/mpp, (y1-y)/mpp); ring = lambda f: [px(f[i]/10, f[i+1]/10) for i in range(0, len(f), 2)]
    def sheet(name, draw):
        im = Image.new('RGBA', (W, Hh), (0, 0, 0, 0)); draw(ImageDraw.Draw(im)); im.save(f'{out}/{name}.webp', quality=82)
        return round(float((np.asarray(im)[:, :, 3] > 0).mean()*100), 5)
    ink = dict(site=sheet('site', lambda g: ([g.line(ring(f) + ring(f)[:1], fill=(31, 95, 208, 255), width=6) for f in model['lines']['plot']],
                                            [g.line(ring(f) + ring(f)[:1], fill=(111, 143, 216, 255), width=3) for f in model['lines']['lots']],
                                            [g.line(ring(f) + ring(f)[:1], fill=(170, 0, 0, 255), width=3) for f in model['lines']['bldline']])),
               build=sheet('build', lambda g: [g.polygon(ring(f), fill=(232, 228, 218, 255), outline=(40, 40, 40, 255)) for f in model['foot']]),
               walk=sheet('walk', lambda g: [g.polygon(ring(f), fill=(217, 212, 200, 235)) for c, f in model['surf']['paving']]),
               green=sheet('green', lambda g: [g.polygon(ring(f), fill=(185, 207, 154, 235)) for c, f in model['surf']['green']]))
    NAMES = dict(site='המגרשים של התוכנית, השכנים וקווי הבניין (התב"ע)', build='הנפח המותר בקרקע (התב"ע, הערכה)', walk='שאר המגרש', green='שצ"פ סמוכים (התב"ע)')
    tops = [v['top'] for v in vols]
    man = dict(tik=tik, title=f'{num}: לפי התב"ע', source=floors['source'], scale=None, w=W, h=Hh, mPerPx=round(mpp, 3), cadTotal=0, unassigned=[],
               raster=True, taba=True, siteArea=round(plotU.area), cal=None,
               findings=[dict(t='אין שרטוט של תוכנית הבינוי', sub=f'המודל הוא הנפח שהתב"ע מתירה ({len(buildings)} נפחים, עד {max(tops):.0f} מ\')' if tops else 'אין נפח בתב"ע למגרשים האלה: רק המגרשים', st='na',
                              note='לבקש מהאדריכל: תוכנית פיתוח כ-PDF עם שכבות, ומודל הבניין (IFC או DWG), דרך הטופס לאדריכל')],
               missing=['road', 'park', 'fire', 'trees', 'water', 'power', 'waste', 'bike', 'shade', 'level'] + [t for t, k in (('build', 'wall'), ('walk', 'paving'), ('green', 'green')) if not model['surf'][k]],
               missingWhy='אין עדיין שרטוט של האדריכל במערכת: המגרשים והנפח הם מהתב"ע. פיתוח, חניה, עצים, כיבוי ותשתיות חסרים.',
               layers=[dict(id=k, name=NAMES[k], file=k + '.webp', ink=ink[k], cad=[]) for k in NAMES if ink[k] > 0])
    json.dump(man, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
    return dict(dir=f'layers/{tik}', title=f'{num}, {rec.get("place") or ""}: לפי התב"ע'.replace(', :', ':'), date=datetime.date.today().strftime('%d.%m.%Y'),
                renewal=bool(rn), raster=True, taba=True), len(buildings), vsrc

def main():
    want = set(sys.argv[1:])
    code = open(os.path.join(ROOT, 'plans-layers.js'), encoding='utf-8').read()
    fidx = os.path.join(ROOT, 'layers', 'index.json'); idx = json.load(open(fidx)) if os.path.exists(fidx) else {}
    seen, gaps = set(), []
    for rec in BT:
        tik = str(rec.get('tik') or '')
        if not tik or rec.get('source') == 'model' or f"'{tik}': {{ dir:" in code: continue
        if want and tik not in want and rec['plan_number'].replace('תב/', '') not in want: continue
        if tik in seen:   # the file number is used by another plan (1754: תב/1730 and תב/1736 are different plans): a key of its own, nothing overwritten
            tik = 'tb' + ''.join(ch for ch in rec['plan_number'] if ch.isdigit()); rec = dict(rec, tik=tik)
        if not rec.get('geometry'): gaps.append(f'{rec["plan_number"]}: אין מגרשים'); continue
        seen.add(tik)
        if tik in idx and not idx[tik].get('taba'): continue   # a real model from auto-model.py wins
        entry, n, vsrc = build(rec, os.path.join(ROOT, 'layers', tik))
        idx[tik] = entry
        print(f'{rec["plan_number"]} (תיק {tik}): {n} נפחים, {vsrc or "בלי נפח"}')
    json.dump(idx, open(fidx, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    if gaps: print('חסר:', '; '.join(gaps))

if __name__ == '__main__': main()
