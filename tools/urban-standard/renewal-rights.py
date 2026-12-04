"""Builds data/renewal-rights.json: table 5 of every urban-renewal plan, per lot, for the click on a volume
in the city twin (plans-city.js, ענת 04.12.2026: "ללחוץ על בניין ולקבל את כל הזכויות שלו בדיוק לפי טבלה 5").

Usage: python3 -I tools/urban-standard/renewal-rights.py <HITCHADSHUT> <plan_models.json> data/renewal-rights.json
  <HITCHADSHUT>/supabase/seed/*.table5.json: table 5 read from each plan's instructions, row per lot, with the page (ref).
  <plan_models.json> = GET {SUPABASE}/rest/v1/plan_models?select=plan_number,lots:model->lots (public read):
     only for a plan without a seed file (the lots of plan_models are derived from the same table, with a note).
Read-only. Rerun with renewal-twin.py, after build_city_twin() in HITCHADSHUT.
"""
import json, sys, glob, os
hit, pm_path, out = sys.argv[1:4]
DROP = {'center', 'panel', 'envelope_m2', 'floor_plate_m2', 'mixed'}   # computed for the model, not table 5
plans = {}
for f in sorted(glob.glob(os.path.join(hit, 'supabase/seed/*.table5.json'))):
    d = json.load(open(f))
    lots = {}
    for r in d['lots']:
        k = str(r.get('lot'))
        row = {a: b for a, b in r.items() if a not in DROP and b not in (None, '', [])}
        lots.setdefault(k, []).append(row)
    plans[d['plan_number']] = {'source': d.get('source') or 'הוראות התכנית, טבלה 5', 'from': 'table5', 'lots': lots}
for p in json.load(open(pm_path)):
    pn = p['plan_number']
    if pn in plans or not p.get('lots'):
        continue
    lots = {}
    for r in p['lots']:
        row = {a: b for a, b in r.items() if a not in DROP and b not in (None, '', [])}
        if 'note' in row: row['ref'] = row.pop('note')
        lots.setdefault(str(r.get('lot')), []).append(row)
    plans[pn] = {'source': 'טבלה 5 כפי שנקלטה במודל התוכנית ב"מה נבנה סביבי" (plan_models)', 'from': 'plan_models', 'lots': lots}
json.dump({'source': 'טבלה 5 בהוראות כל תוכנית התחדשות (HITCHADSHUT supabase/seed, ו-plan_models ב-ASHDODMAP)', 'plans': plans},
          open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(plans), 'plans,', sum(len(v['lots']) for v in plans.values()), 'lots ->', out)
