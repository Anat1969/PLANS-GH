"""אנשי הקשר של כל תוכניות הבינוי לקובץ Excel (ענת, 04.12.2026: "קובץ אקסל של כל אנשי הקשר, עם המיילים והטלפונים,
ולאיזה פרויקט הם שייכים, כדי שאוכל להעביר את המידע").

הרצה: python3 -I tools/contacts-xlsx.py <contacts.json> <plans.json> <data/taba> <out.xlsx>
  <contacts.json> = GET {ASHDODMAP}/rest/v1/ashdod_muni?select=data&id=eq.contacts (מאגר אנשי הקשר של האפליקציה)
  <plans.json>    = GET {ASHDODMAP}/rest/v1/ashdod_plans?select=tik:data->tik,planNum:data->>planNum,projectName:data->>projectName,
                    district:data->>district,location:data->>location,change:data->>change,status:data->>status,deleted:data->deleted,
                    developer:data->>developer,submitter:data->>submitter,meta:data->meta,afc:data->archForm->contacts,consultants:data->consultants
  <data/taba>     = בעלי העניין מסעיף 1.8 בהוראות התב"ע (parties)
אותם מקורות ואותו סדר כמו "בעלי העניין" בחוות הדעת (people ב-plans-opinion.js). קריאה בלבד. הקובץ לא נכנס לריפו.
"""
import json, sys, os, re, datetime
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
cpath, ppath, tdir, out = sys.argv[1:5]
C = json.load(open(cpath))[0]['data']['contacts']
P = [p for p in json.load(open(ppath)) if not p.get('deleted')]
nm = lambda s: re.sub(r'[\s"\'.,()\-־]+', '', re.sub(r'^\s*(אד|אדר|אדריכל)[\'׳]?\s+', '', str(s or ''))).lower()   # "אד' גיל" = "גיל"
em = lambda s: str(s or '').strip().lower()
by_tik = {}
for p in P: by_tik.setdefault(str(p['tik']), []).append(p)
def plan_label(p):
    place = ', '.join(x for x in [p.get('district'), p.get('location')] if x)
    return re.sub(r'\s+', '', p.get('planNum') or '') , (p.get('projectName') or place or '').strip()
TABA = {}
for f in os.listdir(tdir):
    if re.fullmatch(r'\d+\.json', f): TABA[f[:-5]] = json.load(open(os.path.join(tdir, f))).get('parties') or []
rows = []   # one row per plan and person
for p in P:
    m, ct, got = p.get('meta') or {}, p.get('afc') or {}, []
    def add(role, name, phone='', email='', org='', src=''):
        if not str(name or '').strip() or re.fullmatch(r'[\d\s.\-]+', str(name)): return   # "0" בשדה האדריכל: ריק
        cur = next((x for x in got if nm(x['name']) == nm(name)), None)
        if cur:
            cur['phone'] = cur['phone'] or phone or ''; cur['email'] = cur['email'] or email or ''; cur['org'] = cur['org'] or org or ''; return
        got.append({'role': role, 'name': str(name).strip(), 'phone': phone or '', 'email': email or '', 'org': org or '', 'src': src})
    add('יזם', p.get('developer'), m.get('devPhone'), m.get('devEmail'), src='תיק התוכנית')
    if ct.get('dev'): add('יזם, איש קשר', ct['dev'].get('name'), ct['dev'].get('phone'), ct['dev'].get('email'), src='טופס האדריכל')
    add('אדריכל', m.get('archName') or p.get('submitter'), m.get('archPhone'), m.get('archEmail'), src='תיק התוכנית')
    if ct.get('arch'): add('אדריכל אחראי', ct['arch'].get('name'), ct['arch'].get('phone'), ct['arch'].get('email'), src='טופס האדריכל')
    add('מנהל פרויקט', m.get('contactName'), m.get('contactPhone'), m.get('contactEmail'), src='תיק התוכנית')
    for c in C:
        if str(p['tik']) in [str(x) for x in c.get('plans') or []]:
            add(c.get('type') or 'איש קשר', c.get('name'), c.get('phone'), c.get('email'), c.get('org'), 'מאגר אנשי הקשר')
    for c in p.get('consultants') or []:
        if isinstance(c, dict): add(c.get('role') or 'יועץ', c.get('name'), src='יועצי התוכנית')
    for x in TABA.get(str(p['tik']), []):
        add((x.get('role') or '') + ' (לפי התב"ע)', x.get('name'), x.get('phone'), x.get('email'), src=f"הוראות התב\"ע, סעיף {x.get('section', '1.8')}")
    num, place = plan_label(p)
    for g in got:
        rows.append({'plan': num, 'tik': p['tik'], 'place': place, 'taba': (p.get('change') or m.get('zoningPlan') or '').strip(), 'status': p.get('status') or '', **g})
# one row per person: by e-mail, otherwise by name
people = {}
for r in rows:
    k = em(r['email']) or nm(r['name'])
    q = people.setdefault(k, {'name': r['name'], 'org': r['org'], 'roles': [], 'phone': r['phone'], 'email': r['email'], 'plans': [], 'src': []})
    for f in ('org', 'phone', 'email'):
        q[f] = q[f] or r[f]
    if r['role'] not in q['roles']: q['roles'].append(r['role'])
    lab = f"{r['plan']}" + (f" ({r['place']})" if r['place'] else '')
    if lab not in q['plans']: q['plans'].append(lab)
    if r['src'] not in q['src']: q['src'].append(r['src'])
# the same person once with an e-mail and once without: one row (by the name)
named = {}
for k, q in list(people.items()):
    if q['email']: named.setdefault(nm(q['name']), k)
for k, q in list(people.items()):
    t = named.get(nm(q['name']))
    if not q['email'] and t and t != k:
        z = people[t]; z['phone'] = z['phone'] or q['phone']; z['org'] = z['org'] or q['org']
        for f in ('roles', 'plans', 'src'):
            z[f] += [x for x in q[f] if x not in z[f]]
        del people[k]
# pool contacts without any plan (still worth passing on)
seen = set(people)
for c in C:
    k = em(c.get('email')) or nm(c.get('name'))
    if k and k not in seen:
        people[k] = {'name': c.get('name', ''), 'org': c.get('org', ''), 'roles': [c.get('type') or ''], 'phone': c.get('phone', ''), 'email': c.get('email', ''), 'plans': [], 'src': ['מאגר אנשי הקשר']}
        seen.add(k)

wb = Workbook()
H = Font(bold=True, color='FFFFFF'); HF = PatternFill('solid', fgColor='111111')
def sheet(ws, head, data, widths):
    ws.sheet_view.rightToLeft = True
    ws.append(head)
    for c in ws[1]: c.font = H; c.fill = HF; c.alignment = Alignment(horizontal='right', vertical='center')
    for d in data: ws.append(d)
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment = Alignment(horizontal='right', vertical='top', wrap_text=True); c.number_format = '@'
    ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
pl = sorted(people.values(), key=lambda q: (-len(q['plans']), q['name']))
ws = wb.active; ws.title = 'אנשי קשר'
sheet(ws, ['שם', 'ארגון', 'תפקיד', 'טלפון', 'דוא"ל', 'מספר תוכניות', 'תוכניות', 'מקור'],
      [[q['name'], q['org'] if q['org'] != q['name'] else '', ', '.join(x for x in q['roles'] if x), str(q['phone'] or ''), q['email'], len(q['plans']), '\n'.join(q['plans']), ', '.join(x for x in q['src'] if x)] for q in pl],
      [26, 28, 26, 15, 32, 9, 42, 26])
ws2 = wb.create_sheet('לפי תוכנית')
rows.sort(key=lambda r: (r['plan'], r['role']))
sheet(ws2, ['תוכנית בינוי', 'תיק', 'מקום', 'תב"ע', 'סטטוס', 'תפקיד', 'שם', 'ארגון', 'טלפון', 'דוא"ל', 'מקור'],
      [[r['plan'], str(r['tik']), r['place'], r['taba'], r['status'], r['role'], r['name'], r['org'] if r['org'] != r['name'] else '', str(r['phone'] or ''), r['email'], r['src']] for r in rows],
      [12, 7, 28, 14, 10, 24, 26, 26, 15, 32, 22])
ws3 = wb.create_sheet('על הקובץ')
ws3.sheet_view.rightToLeft = True
no_mail = sum(1 for q in pl if not q['email']); no_phone = sum(1 for q in pl if not q['phone'])
for line in [['אנשי הקשר של תוכניות הבינוי, עיריית אשדוד'], [f"הופק: {datetime.date.today().strftime('%d.%m.%Y')}, מהנתונים בענן של האפליקציה (קריאה בלבד)"], [''],
             [f'{len(pl)} אנשי קשר, {len(rows)} שיוכים לתוכניות, {len(P)} תוכניות.'], [f'בלי דוא"ל: {no_mail}. בלי טלפון: {no_phone}.'], [''],
             ['הגיליון "אנשי קשר": שורה לכל אדם, עם כל התוכניות שלו. אותו אדם זוהה לפי הדוא"ל, ובלעדיו לפי השם.'],
             ['הגיליון "לפי תוכנית": שורה לכל תוכנית ואיש קשר. הסינון בכותרת מציג תוכנית אחת.'],
             ['המקורות: תיק התוכנית, טופס האדריכל, מאגר אנשי הקשר, ובעלי העניין מסעיף 1.8 בהוראות התב"ע.'],
             ['תיק 1754 משמש לשתי תוכניות (תב/1730 ותב/1736). איש קשר של התיק משויך לשתיהן.']]:
    ws3.append(line)
ws3['A1'].font = Font(bold=True, size=13); ws3.column_dimensions['A'].width = 110
wb.save(out)
print(len(pl), 'people,', len(rows), 'plan links,', no_mail, 'without e-mail ->', out)
