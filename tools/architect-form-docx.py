# Builds the architect's Word form for a building plan from the IFC storey table (first used for תב/2002, 01.12.2026).
# usage: python3 -I tools/architect-form-docx.py <storeys.json> <out.docx>   (storeys.json: {"rows":[{storey,z0,z1,area_outline_m2}]})
# The plan values (table 5, findings) are written for תב/2002; edit them per plan.
import sys, json
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

rows = json.load(open(sys.argv[1]))['rows']
out = sys.argv[2]

NAVY = RGBColor(0x1F, 0x2A, 0x44)
GREY = RGBColor(0x66, 0x66, 0x66)
FILL = 'FFF7D6'   # field to fill
KNOWN = 'DCE8F7'  # known value
T5 = 'תמל/1062, הוראות התוכנית, טבלה 5, עמ\' 20, תא שטח 19'
IFC = 'מגרש 19.ifc (Archicad, 29.11.2026), מדידה במודל'

d = Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
for m in ('left_margin', 'right_margin'):
    setattr(sec, m, Cm(1.8))
sec.top_margin = sec.bottom_margin = Cm(1.6)
sec._sectPr.append(OxmlElement('w:bidi'))

st = d.styles['Normal']
st.font.name = 'Arial'
st.font.size = Pt(10)
st.element.rPr.rFonts.set(qn('w:cs'), 'Arial')
st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
szcs = OxmlElement('w:szCs'); szcs.set(qn('w:val'), '20'); st.element.rPr.append(szcs)


def rtl(p):
    pPr = p._p.get_or_add_pPr()
    b = OxmlElement('w:bidi'); pPr.append(b)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    return p


def run(p, text, bold=False, color=None, size=None):
    r = p.add_run(text)
    rPr = r._r.get_or_add_rPr()
    rPr.append(OxmlElement('w:rtl'))
    if bold:
        r.bold = True
        rPr.append(OxmlElement('w:bCs'))
    if color is not None:
        r.font.color.rgb = color
    if size:
        r.font.size = Pt(size)
        s = OxmlElement('w:szCs'); s.set(qn('w:val'), str(int(size * 2))); rPr.append(s)
    return r


def para(text='', bold=False, color=None, size=None, space=4):
    p = rtl(d.add_paragraph())
    p.paragraph_format.space_after = Pt(space)
    if text:
        run(p, text, bold, color, size)
    return p


def head(text):
    p = para(text, True, NAVY, 13, 6)
    p.paragraph_format.space_before = Pt(12)
    return p


def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    s = OxmlElement('w:shd'); s.set(qn('w:val'), 'clear'); s.set(qn('w:color'), 'auto'); s.set(qn('w:fill'), color)
    tcPr.append(s)


def table(header, data, widths, fills=None):
    t = d.add_table(rows=1, cols=len(header))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = t._tbl.tblPr
    tblPr.append(OxmlElement('w:bidiVisual'))
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ''
        run(rtl(c.paragraphs[0]), h, True, None, 9)
        shade(c, 'D9DEE7')
    for r in data:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = ''
            run(rtl(cells[i].paragraphs[0]), str(v), False, GREY if (fills and fills[i] == 'src') else None, 8 if (fills and fills[i] == 'src') else 9)
            if fills:
                if fills[i] == 'fill':
                    shade(cells[i], FILL)
                elif fills[i] == 'known':
                    shade(cells[i], KNOWN)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    para('', space=2)
    return t


# ---- title ----
para('עיריית אשדוד, אדריכלית העיר', True, GREY, 9)
para('טופס לאדריכל: תוכנית בינוי תב/2002, מגרש 19', True, NAVY, 18, 2)
para('קריית פארק לכיש. תאריך: 01.12.2026. מספר תיק: 2002.', False, GREY, 10, 8)

p = para()
run(p, 'מה מבקשים: ', True)
run(p, 'למלא את כל השדות בצהוב, לאשר או לתקן את הערכים בכחול, ולצרף את הקבצים בסעיף 9. כל ערך בכחול נלקח מהוראות התב"ע או נמדד במודל ששלחתם, והמקור רשום לידו. ערך שמסומן "הערכה" לא נבדק מול מסמך חתום.')
p = para()
run(p, 'למה: ', True)
run(p, 'הבדיקה הראשונה של המודל מול טבלה 5 מצאה פערים גדולים (סעיף 8). בלי טבלת שטחים, מיקום מעוגן ותוכנית פיתוח אי אפשר להעביר את התוכנית לוועדה.')

p = para(space=8)
run(p, 'מקרא: ', True)
run(p, 'כחול = ידוע, לאישור או לתיקון. ')
run(p, 'צהוב = למילוי.')

# ---- 1 identification ----
head('1. זיהוי')
K, F, S = 'known', 'fill', 'src'
table(['שדה', 'ערך', 'מקור', 'אישור / תיקון'], [
    ['מספר תוכנית בינוי', 'תב/2002', 'פתיחת תיק, 01.12.2026', ''],
    ['תב"ע חלה', 'תמל/1062 (קריית פארק לכיש)', 'הערכה: שם התיקייה "מגרש 19" וגודל המגרש. במודל אין מספר תב"ע', ''],
    ['תא שטח (מגרש)', '19', 'שם התיקייה בדרייב', ''],
    ['שטח המגרש (מ"ר)', '7,099', T5, ''],
    ['ייעוד', 'מגורים', T5, ''],
    ['גוש', '', '', ''],
    ['חלקה / חלקות', '', '', ''],
    ['כתובת', '', '', ''],
    ['תב"ע נוספת או הקלה מבוקשת', '', '', ''],
], [3.6, 4.6, 5.6, 3.6], [None, K, S, F])
para('אם התב"ע או המגרש אינם נכונים: לציין את הנכונים. כל ההשוואה בסעיפים 3 עד 8 תיבדק מחדש.', False, GREY, 9)

# ---- 2 contacts ----
head('2. בעלי עניין')
table(['תפקיד', 'שם', 'חברה', 'טלפון', 'מייל'], [
    ['יזם', '', '', '', ''],
    ['אדריכל', '', '', '', ''],
    ['מנהל פרויקט', '', '', '', ''],
    ['אדריכל נוף', '', '', '', ''],
    ['יועץ תנועה', '', '', '', ''],
    ['יועץ תשתיות וניקוז', '', '', '', ''],
    ['יועץ בטיחות אש', '', '', '', ''],
], [3.2, 3.4, 3.4, 3.0, 4.4], [None, F, F, F, F])

# ---- 3 table 5 ----
head('3. טבלה 5: מותר מול מבוקש')
para('המותר לפי ' + T5 + '. במודל נמדד מתאר הקירות, ולכן "נמדד במודל" הוא ברוטו ולא שטח עיקרי.', False, GREY, 9)
table(['נושא', 'מותר בתב"ע', 'נמדד במודל (הערכה)', 'מבוקש (למילוי)', 'הסבר לפער'], [
    ['שטח עיקרי מעל הקרקע (מ"ר)', '19,320', 'ברוטו כ-48,490 (כל הקומות מעל הקרקע)', '', ''],
    ['שטח שירות מעל הקרקע (מ"ר)', '7,608', '', '', ''],
    ['מרפסות (מ"ר)', '2,520', '', '', ''],
    ['סה"כ מעל הקרקע (מ"ר)', '29,448', 'כ-48,490', '', ''],
    ['שטח שירות מתחת לקרקע (מ"ר)', '12,270', '', '', ''],
    ['תכסית (%)', '45% (כ-3,195 מ"ר)', 'כ-57% (קומת קרקע כ-4,061 מ"ר)', '', ''],
    ['מספר יח"ד', '210', 'אין חללים במודל', '', ''],
    ['קומות מעל הקרקע', '19', '29 (קרקע, א עד כח)', '', ''],
    ['קומות מתחת לקרקע', '3', '4 (מפלסים 4.5- עד 12.5-)', '', ''],
    ['גובה הבניין (מ\')', 'לא נקבע במטרים', 'כ-98.2 גג, כ-101.5 גג עליון', '', ''],
    ['קו בניין קדמי (מ\')', 'לפי התשריט', 'המודל לא מעוגן', '', ''],
    ['קו בניין צידי (מ\')', 'לפי התשריט', 'המודל לא מעוגן', '', ''],
    ['קו בניין אחורי (מ\')', 'לפי התשריט', 'המודל לא מעוגן', '', ''],
], [3.6, 2.8, 3.8, 2.8, 4.4], [None, K, K, F, F])
para('הערות לטבלה 5 בהוראות: הערה א, מספר הקומות בטבלה הוא המרבי. הערה ג, מותר להוסיף קומות חניה בלי לשנות את סך שטחי השירות מתחת לקרקע. הערה ה, מותרת קומה מקורה חלקית על הגג בבנייה גבוהה. לבדוק מול נוסח ההוראות.', False, GREY, 9)

# ---- 4 floors ----
head('4. קומות: שימוש, שטח ודירות')
para('שם הקומה, המפלס והמתאר נלקחו מהמודל. נא למלא שימוש, שטח עיקרי, שירות, מרפסות ומספר דירות לכל קומה.', False, GREY, 9)
fl = [['חניה 4- עד 1-', '4.5- עד 12.5-', '', '', '', '', '', '']]
for r in rows:
    name = r['storey'].replace('חדש', '').replace('קומה-', 'קומה ').replace(' מגורים', '').strip()
    fl.append([name, f"{r['z0']:.1f} עד {r['z1']:.1f}", f"{r['area_outline_m2']:,}", '', '', '', '', ''])
table(['קומה', 'מפלס (מ\')', 'מתאר במודל (מ"ר)', 'שימוש', 'עיקרי', 'שירות', 'מרפסות', 'יח"ד'], fl,
      [3.0, 2.4, 2.2, 2.6, 1.8, 1.8, 1.8, 1.4], [K, K, K, F, F, F, F, F])
para('שאלה: קומות א עד ח (מסד רחב, 2,330 עד 3,700 מ"ר לקומה) אינן מסומנות במודל. מה השימוש בהן? אם מגורים, כמה דירות בכל קומה?', True, NAVY, 10)

# ---- 5 mix ----
head('5. תמהיל דירות')
para('לפי סעיף 4.1 בהוראות: 25% דירות קטנות בכלל התוכנית, ולא יותר מ-30% דירות קטנות בבניין אחד. לבדוק את ההגדרה של "דירה קטנה" בהוראות.', False, GREY, 9)
table(['סוג דירה', 'שטח עיקרי ממוצע (מ"ר)', 'מספר דירות', 'אחוז'], [
    ['2 חדרים', '', '', ''], ['3 חדרים', '', '', ''], ['4 חדרים', '', '', ''],
    ['5 חדרים', '', '', ''], ['דירות גן / פנטהאוז', '', '', ''], ['סה"כ', '', '', '100%'],
], [4.4, 4.4, 4.4, 4.2], [None, F, F, F])

# ---- 6 parking ----
head('6. חניה ותנועה')
table(['נושא', 'ידוע', 'למילוי'], [
    ['תקן חניה', 'התקן התקף בעת מתן ההיתר (סעיף 6.7)', ''],
    ['חניות נדרשות לפי התקן', '', ''],
    ['חניות מוצעות (רכב, נכים, אופנוע, אופניים)', '4 קומות חניה במודל', ''],
    ['עמדות טעינה לרכב חשמלי', '', ''],
    ['מיקום רמפה לחניון ושיפוע', '', ''],
    ['כניסה לרכב מהרחוב (שם הרחוב)', '', ''],
], [5.6, 5.8, 6.0], [None, K, F])

# ---- 7 development ----
head('7. פיתוח, בטיחות וסביבה')
table(['נושא', 'ידוע', 'למילוי'], [
    ['מרחק בין בניינים', '12 מ\' לפחות בין בניינים של 9 קומות ומעלה (סעיף 4.1.2 א 2)', ''],
    ['מצע גידול מעל חניון', '40 ס"מ לגינון, 100 ס"מ לעצים (עמ\' 17)', ''],
    ['שטח חלחול (מ"ר ו-%)', '', ''],
    ['עצים: קיימים, לשימור, לכריתה, מוצעים', '', ''],
    ['רחבת כיבוי ודרך גישה לכבאית', 'לא מופיעה במודל', ''],
    ['חדר אשפה ופינוי', '', ''],
    ['חדר שנאים וגז', '', ''],
    ['ניהול נגר (נפח השהיה, מ"ק)', '', ''],
    ['מבנה ציבור או שטח ציבורי בתוך המגרש', '', ''],
    ['זיקת הנאה למעבר', '', ''],
], [5.0, 6.4, 6.0], [None, K, F])

# ---- 8 findings ----
head('8. ממצאים שדורשים תשובה')
for i, t in enumerate([
    '29 קומות מעל הקרקע מול 19 בטבלה 5. מה מקור 10 הקומות הנוספות?',
    'תכסית כ-57% מול 45% מותר (הערכה מקומת הקרקע). נא לצרף חישוב תכסית.',
    'ברוטו כ-48,490 מ"ר מעל הקרקע מול 29,448 מ"ר מותר (עיקרי, שירות ומרפסות). נא לצרף טבלת שטחים.',
    '4 קומות חניה מול 3. האם סך שטחי השירות מתחת לקרקע נשאר 12,270 מ"ר (הערה ג)?',
    'חניה במפלסים התחתונים חורגת כ-295 מ"ר מגבול מגרש 19 בהתאמה המשוערת. אם המודל ממוקם נכון, נדרש הסבר.',
    'אין במודל קואורדינטות, דירות, שימושים בקומות המסד ותוכנית פיתוח.',
], 1):
    para(f'{i}. {t}')
    p = para(); run(p, 'תשובה: ', True); run(p, '_' * 70, color=GREY)

# ---- 9 files ----
head('9. קבצים לצרף')
table(['קובץ', 'דרישה', 'צורף'], [
    ['מודל IFC או RVT מעוגן', 'בקואורדינטות רשת ישראל החדשה (ITM), או שתי נקודות עם קואורדינטות', ''],
    ['טבלת שטחים', 'לפי קומות ולפי טבלה 5: עיקרי, שירות, מרפסות, מעל ומתחת לקרקע', ''],
    ['תוכנית פיתוח', 'PDF וקטורי עם שכבות (ייצוא מ-AutoCAD), בקנה מידה', ''],
    ['תוכניות קומה', 'קרקע, מסד טיפוסי, מגורים טיפוסית, גג (DWG או PDF)', ''],
    ['חזיתות וחתכים', 'עם מפלסים ורום 0.00', ''],
    ['הדמיות', 'JPG', ''],
    ['נספח תנועה וחניה', 'כולל מאזן חניה', ''],
], [4.2, 9.6, 3.6], [None, None, F])

para('', space=8)
p = para(); run(p, 'החזרה: ', True); run(p, 'נא להחזיר את הטופס המלא ואת הקבצים למשרד אדריכלית העיר, עיריית אשדוד.')
para('הטופס הופק ממערכת תוכניות הבינוי. הערכים בכחול הם נקודת פתיחה לבדיקה, ולא החלטה.', False, GREY, 8)

d.save(out)
print('ok', out)
