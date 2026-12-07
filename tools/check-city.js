#!/usr/bin/env node
// בדיקת דף הכניסה (plans-city.js): כל תוכנית במקום, נפחים תקינים, השמש זזה, הקרוסלה והמעבר לתוכנית.
// 25.11.2026: מבנים קיימים, שלושה מצבים, קרוסלה מהאחרונה לראשונה בלי לולאה, ריחוף ממקד ולחיצה נכנסת.
// הרצה: node tools/check-city.js [תיקייה לצילומים]. אריחי המפה מוחלפים באפור, והענן לא נגיש.
const http = require('http'), fs = require('fs'), path = require('path'), { chromium } = require('playwright');
const root = path.join(__dirname, '..'), shots = process.argv[2];
let fail = 0; const ok = (c, m) => { console.log((c ? '✓ ' : '✗ ') + m); if(!c) fail++; };
// נתונים: כל נפח בתוך אשדוד, וגובה חיובי
const D = JSON.parse(fs.readFileSync(path.join(root, 'data/city.json'), 'utf8'));
let bad = 0, n = 0; Object.values(D.taba).forEach(t => t.f.forEach(f => { n++; if(!(f.top > f.base) || f.r.some(([x, y]) => x < 34.55 || x > 34.75 || y < 31.70 || y > 31.88)) bad++; }));
ok(n > 0 && !bad, `${n} נפחים ב-${Object.keys(D.taba).length} תב"עות, כולם באשדוד ועם גובה`);
const GRAY = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mN4+O7NfwAJRwPg3+d5DwAAAABJRU5ErkJggg==', 'base64');
const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, d) => { if(e){ r.statusCode = 404; return r.end(); } r.setHeader('Content-Type', /\.html$/.test(f) ? 'text/html' : /\.m?js$/.test(f) ? 'text/javascript' : /\.css$/.test(f) ? 'text/css' : 'application/json'); r.end(d); }); });
srv.listen(0, async () => {
  const port = srv.address().port, b = await chromium.launch({ args:['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
  for(const vp of [{ width:1440, height:900, tag:'1440' }, { width:390, height:844, tag:'390' }]){
    const pg = await b.newPage({ viewport:{ width:vp.width, height:vp.height } });
    await pg.route('**/*', r => { const u = r.request().url(); if(u.startsWith('http://localhost:' + port)) return r.continue();
      if(u.includes('arcgisonline')) return r.fulfill({ status:200, body:GRAY, contentType:'image/png', headers:{ 'Access-Control-Allow-Origin':'*' } });
      if(u.includes('supabase.co')) return r.fulfill({ status:200, body:'[]', contentType:'application/json' }); return r.abort(); });
    const errs = []; pg.on('pageerror', e => errs.push(e.message));
    await pg.goto(`http://localhost:${port}/index.html`); await pg.waitForSelector('#cityIntro .cy-card', { timeout:40000 }).catch(() => {});
    const a = await pg.evaluate(() => ({ cards:document.querySelectorAll('#cityIntro .cy-card').length, canvas:!!document.querySelector('#cityScene canvas'), clock:document.getElementById('cityClock').textContent,
      sub:document.getElementById('citySub').textContent, thumbs:document.querySelectorAll('#cityIntro .cy-img img').length, plans:livePlans().length }));
    ok(a.canvas, `${vp.tag}: הסצנה מצוירת`);
    const ord = await pg.evaluate(() => [...document.querySelectorAll('#cityIntro .cy-card b')].map(b => +b.textContent.replace(/\D/g, '') || 0));
    ok(a.cards > 0 && ord.every((v, i) => !i || v <= ord[i-1]) && new Set(ord).size === ord.length, `${vp.tag}: בקרוסלה ${a.cards} תוכניות (מתוך ${a.plans}), מהאחרונה לראשונה, בלי כפילות. ${a.sub}`);
    ok(/תב"עות/.test(a.sub) && !/טוען/.test(a.sub), `${vp.tag}: הכותרת מתעדכנת מיד, בלי מסך טעינה`);
    await pg.waitForFunction(() => document.querySelectorAll('#cityIntro .cy-img img').length >= document.querySelectorAll('#cityIntro .cy-card').length - 2, null, { timeout:120000 }).catch(() => {});
    const th = await pg.evaluate(() => document.querySelectorAll('#cityIntro .cy-img img').length);
    ok(th >= a.cards - 2, `${vp.tag}: ${th} מתוך ${a.cards} כרטיסים עם הדמיה או תמונת נפחים (נוצרות ברקע)`);
    const rr = await pg.evaluate(() => [...document.querySelectorAll('#cityIntro .cy-img img')].filter(i => /renders\//.test(i.getAttribute('src'))).length);
    ok(rr >= 15, `${vp.tag}: ${rr} כרטיסים עם הדמיה אמיתית מ"מרחב מדבר"`);
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-a.png`) });
    await pg.waitForTimeout(9000);
    const c2 = await pg.evaluate(() => document.getElementById('cityClock').textContent);
    ok(c2 !== a.clock, `${vp.tag}: השעון זז: ${a.clock} → ${c2}`);
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-b.png`) });
    for(const m of ['exist', 'plan', 'build']){ await pg.$eval(`#cityModes [data-mode="${m}"]`, e => e.click()); await pg.waitForTimeout(300); }
    ok(await pg.$eval('#cityModes .on', e => e.dataset.mode) === 'build', `${vp.tag}: שלושה מצבים: היום, מתוכנן, אחרי`);
    await pg.$eval('#cityIntro .cy-card', e => e.dispatchEvent(new MouseEvent('mouseover', { bubbles:true }))); await pg.waitForTimeout(1800);
    ok(await pg.$('#cityIntro .cy-info'), `${vp.tag}: ריחוף על כרטיס מתמקד בתוכנית`);
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-c.png`) });
    // לחיצה על כרטיס: דף התוכנית בתוך המודל התאום (זום אין), עם ההדמיה בדף הראשון, ואז התיק המלא
    await pg.$eval('#cityIntro .cy-card', e => e.click()); await pg.waitForTimeout(2000);
    const pf = await pg.evaluate(() => { const f = document.querySelector('#cityIntro .cy-file'); return f && { plan:document.getElementById('cityIntro').classList.contains('cy-plan'), img:!!f.querySelector('.cy-fig img'), name:f.querySelector('.cy-name').textContent, hash:location.hash, strip:getComputedStyle(document.getElementById('cityStrip')).display }; });
    ok(pf && pf.plan && pf.img && /&plan$/.test(pf.hash) && pf.strip === 'none', `${vp.tag}: לחיצה על כרטיס פותחת את דף התוכנית במודל התאום, עם ההדמיה (${pf && pf.name})`);
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-plan.png`) });
    await pg.$eval('#cityIntro [data-pp="only"]', e => e.click()); await pg.waitForTimeout(500);
    ok(await pg.evaluate(() => !!window._city.only), `${vp.tag}: "רק התוכנית" מבודד אותה`);
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-only.png`) });
    await pg.$eval('#cityIntro [data-pp="1"]', e => e.click()); await pg.waitForTimeout(800);
    ok(await pg.evaluate(() => !!document.querySelector('#cityIntro .cy-file') && document.querySelector('#cityIntro .cy-fnav small').textContent.startsWith('2 ')), `${vp.tag}: הבאה עוברת לתוכנית הבאה`);
    await pg.$eval('#cityIntro [data-pp="file"]', e => e.click()); await pg.waitForTimeout(800);
    ok(!(await pg.$('#cityIntro')), `${vp.tag}: "התיק המלא" נכנס לתיק`);
    // קישור ישיר לתוכנית, משפט ציבורי, שיתוף, ובלי פרטים פנימיים
    await pg.goto(`http://localhost:${port}/index.html#city=1913`); await pg.waitForSelector('#cityIntro .cy-info', { timeout:40000 }).catch(() => {});
    await pg.waitForTimeout(800);
    const d = await pg.evaluate(() => { const b = document.querySelector('#cityIntro .cy-info'); return { t:b ? b.textContent : '', say:b ? b.querySelector('.cy-say').textContent : '' }; });
    ok(/1913/.test(d.t) && /יח"ד/.test(d.say), `${vp.tag}: #city=1913 נפתח ממוקד, עם משפט: ${d.say}`);
    await pg.$eval('#cityShare', e => e.click()); await pg.waitForTimeout(400);
    const sh = await pg.evaluate(() => window._cityShared || '');
    ok(/#city=1913$|#city$/.test(sh), `${vp.tag}: שיתוף: ${sh}`);
    const txt = await pg.evaluate(() => document.getElementById('cityIntro').textContent);
    ok(!/דמרי|רבייב|איבריקה|ספיר התחדשות|\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}/.test(txt), `${vp.tag}: בדף הציבורי אין יזם ואין תאריך`);
    // לחיצה על נפח התחדשות: הזכויות של המגרש לפי טבלה 5, בעמודת הצד ולא על המודל (ענת, 04.12.2026)
    await pg.goto(`http://localhost:${port}/index.html`); await pg.waitForSelector('#cityIntro .cy-card', { timeout:40000 }).catch(() => {}); await pg.waitForTimeout(1800);   // טעינה נקייה: בטלפון דף התוכנית הקודם משנה את גודל הסצנה
    const rt = await pg.evaluate(async () => { const c = window._city, cv = c.canvas; c.setAuto(false); c.pause(true); await new Promise(q => setTimeout(q, 2500)); const r = cv.getBoundingClientRect(); let at = null;   // המצלמה נעצרת (damping) לפני הבחירה
      for(let y = r.top + 40; y < r.bottom - 20 && !at; y += 12) for(let x = r.left + 60; x < r.right - 20 && !at; x += 12){ const v = c.pickAt(x, y); if(v && v.kind === 'volume' && v.src === 'renewal') at = [x, y, v.plan, v.lot]; }
      if(!at) return null; const o = { clientX:at[0], clientY:at[1], bubbles:true, pointerId:1 };   // הלחיצה בעוד המודל עצור: בטלפון הסצנה משנה גודל כשעמודת הצד נסגרת
      cv.dispatchEvent(new PointerEvent('pointerdown', o)); cv.dispatchEvent(new PointerEvent('pointerup', o)); cv.dispatchEvent(new MouseEvent('click', o)); c.pause(false);
      for(let i = 0; i < 100 && !document.querySelector('.cy-rights .cy-t5'); i++) await new Promise(q => setTimeout(q, 150));
      const p = document.querySelector('.cy-rights'), sc = document.getElementById('cityScene').getBoundingClientRect(), sd = document.getElementById('citySide').getBoundingClientRect();
      return { plan:at[2], lot:at[3], rows:p ? p.querySelectorAll('.cy-t5 tr').length : 0, src:!!(p && /לפי התוכנית|המקור/.test(p.textContent)), apart:sd.width > 0 && (sd.left >= sc.right - 1 || sd.bottom <= sc.top + 1 || sd.top >= sc.bottom - 1) }; });
    ok(rt && rt.rows >= 3 && rt.src && rt.apart, `${vp.tag}: לחיצה על נפח פותחת את טבלה 5 של המגרש, עם מקור, ליד המודל ולא עליו` + (rt ? ` (${rt.plan}, מגרש ${rt.lot}, ${rt.rows} שורות)` : ""));
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-rights.png`) });
    await pg.keyboard.press('Escape'); await pg.waitForTimeout(300);
    ok(!(await pg.$('.cy-rights')), `${vp.tag}: Esc סוגר את הזכויות`);
    // מותר מול מבוקש (ענת, 07.12.2026): מבוקש מדומה בתיק 1913 (בלי כתיבה לענן), דף התוכנית, ואז מגרש
    await pg.evaluate(() => { const p = livePlans().find(x => String(x.planNum || '').replace(/\D/g, '') === '1913'); const pl = (p.plots || []).find(x => x && x.num);
      window._reqP = p; window._reqPl = pl; if(pl) pl.proposed = { floors:'99', height:'5' }; window.closeCity(); location.hash = '#city=1913&plan'; });
    await pg.waitForSelector('#cityIntro .cy-lots [data-lr]', { timeout:40000 }).catch(() => {});
    const rq = await pg.evaluate(async () => { const pl = window._reqPl, b = (pl && document.querySelector(`.cy-lots [data-lr="${pl.num}"]`)) || document.querySelector('.cy-lots [data-lr]'); if(!b) return null;
      if(!pl){ const p = window._reqP; p.plots = (p.plots || []).concat([{ num:b.dataset.lr, proposed:{ floors:'99', height:'5' } }]); }   // בנתוני ברירת המחדל אין מגרשים בתיק
      b.click(); for(let i = 0; i < 100 && !document.querySelector('.cy-rights .cy-vs'); i++) await new Promise(q => setTimeout(q, 150));
      const p = document.querySelector('.cy-rights'); if(!p) return { lot:b.dataset.lr };
      return { lot:b.dataset.lr, head:!!p.querySelector('.cy-vs thead'), q:[...p.querySelectorAll('td.cy-rq')].map(t => t.textContent).filter(t => t !== '—'), over:p.querySelectorAll('td.cy-over').length, note:/מבוקש:.*תב\/1913/.test(p.textContent) }; });
    ok(rq && rq.head && rq.q.some(t => /99/.test(t)) && rq.over >= 1 && rq.note, `${vp.tag}: דף התוכנית, מגרש ${rq && rq.lot}: מותר מול מבוקש, חריגה מסומנת במילים` + (rq ? ` (${(rq.q || []).join(' | ')})` : ''));
    if(shots) await pg.screenshot({ path:path.join(shots, `city-${vp.tag}-requested.png`) });
    await pg.keyboard.press('Escape'); await pg.waitForTimeout(400);
    ok(!!(await pg.$('#cityIntro .cy-file')) && !(await pg.$('.cy-rights')), `${vp.tag}: Esc מהזכויות חוזר לדף התוכנית`);
    // כלי הניווט: אייקונים בלי רקע, והשם כתוב מתחת
    const nv = await pg.evaluate(() => [...document.querySelectorAll('.cy-nav .cy-ib')].map(b => ({ l:(b.querySelector('.cy-l') || {}).textContent, bg:getComputedStyle(b).backgroundColor })));
    ok(nv.length >= 5 && nv.every(x => x.l && /rgba\(0, 0, 0, 0\)|transparent/.test(x.bg)), `${vp.tag}: ${nv.length} כלי ניווט, אייקון עם שם ובלי רקע: ${nv.map(x => x.l).join(', ')}`);
    ok(!errs.length, `${vp.tag}: בלי שגיאות בדף` + (errs.length ? ': ' + errs[0] : ''));
    if(vp.width > 1000){ await pg.evaluate(() => window.closeCity()); await pg.waitForTimeout(200); await pg.$eval('.logo', e => e.click()); await pg.waitForSelector('#cityIntro .cy-card', { timeout:40000 }).catch(() => {});
      ok(!!(await pg.$('#cityIntro')), `${vp.tag}: הלוגו של האפליקציה מחזיר למודל התאום`); }
    await pg.close();
  }
  await b.close(); srv.close();
  if(fail){ console.error(fail + ' בדיקות נכשלו'); process.exit(1); }
  console.log('כל בדיקות דף הכניסה עברו');
});
