#!/usr/bin/env python3
"""سحب بطيء ومهذّب لتشكيلات الأندية من Transfermarkt (صفحة kader المفصّلة): القيمة السوقية والعقد والنادي الحالي.
- طلب واحد كل ~4 ثوانٍ وبوكيل مستخدم صريح، ويتوقف فوراً عند أول حظر (403/429): لا تحايل ولا تدوير عناوين.
- الوضع probe: 3 أندية فقط لاختبار الجدوى. الوضع run: كل الأندية الموجودة في tools/tm_players.csv.gz (عمود cid).
المخرجات: data/tm_scraped.json = {معرّف_اللاعب: {n, cid, club, val, ct, dob, pos}}.
تنبيه قانوني: هذا السحب يخالف شروط استخدام الموقع؛ المسؤولية على صاحب المشروع."""
import json, random, re, sys, time, urllib.request, urllib.error, datetime
from pathlib import Path
from bs4 import BeautifulSoup

MODE = sys.argv[1] if len(sys.argv) > 1 else 'probe'
UA = 'Mozilla/5.0 (compatible; ManagerXI-data-refresh/1.0; polite-low-rate)'
OUT = Path('tm/tm_scraped.json')
today = datetime.date.today()
season = today.year if today.month >= 7 else today.year - 1

def parse_value(t):
    t = (t or '').replace('€', '').replace(',', '').strip().lower()
    m = re.match(r'^([\d.]+)\s*(m|k|th\.?)?$', t)
    if not m: return None
    v = float(m.group(1)); u = m.group(2) or ''
    return v * (1e6 if u == 'm' else 1e3 if u.startswith(('k', 'th')) else 1)

def fetch(cid):
    url = f'https://www.transfermarkt.com/-/kader/verein/{cid}/saison_id/{season}/plus/1'
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
    except Exception as e:
        return 0, ''

def parse(html, cid):
    soup = BeautifulSoup(html, 'html.parser')
    club = (soup.find('h1') or soup.title or soup).get_text(' ', strip=True)[:60]
    rows = []
    for tr in soup.select('table.items > tbody > tr'):
        a = tr.select_one('a[href*="/profil/spieler/"]')
        if not a: continue
        pid = re.search(r'/spieler/(\d+)', a['href']).group(1)
        tds = tr.find_all('td', recursive=False)
        txt = [td.get_text(' ', strip=True) for td in tds]
        val = None
        vc = tr.select_one('td.rechts.hauptlink')
        if vc: val = parse_value(vc.get_text(strip=True))
        dob = next((re.sub(r'\s*\(\d+\)', '', t) for t in txt if re.search(r'\(\d{2}\)$', t)), None)
        rows.append({'id': pid, 'n': a.get_text(strip=True) or a.get('title'), 'cid': str(cid), 'club': club,
                     'val': val, 'dob': dob, 'cols': txt[:14] if MODE == 'probe' else None})
    return rows

cids = [x.strip() for x in open('cids.txt') if x.strip()]
if MODE == 'probe': cids = cids[:3]
data = json.loads(OUT.read_text()) if OUT.exists() else {}
done = {v['cid'] for v in data.values()}
t0 = time.time()
for i, cid in enumerate(cids):
    if cid in done: continue
    if time.time() - t0 > 100 * 60: print('time limit'); break
    time.sleep(random.uniform(3, 7))
    st, html = fetch(cid)
    print('club', cid, 'status', st, 'bytes', len(html))
    if st in (403, 429, 503) or st == 0:
        print('BLOCKED or unreachable: stopping (no evasion attempted)'); break
    rows = parse(html, cid)
    print('  players parsed:', len(rows), rows[:2] if MODE == 'probe' else '')
    for r in rows: data[r['id']] = {k: v for k, v in r.items() if k != 'cols' and k != 'id'}
    if i % 20 == 0: OUT.parent.mkdir(exist_ok=True); OUT.write_text(json.dumps(data, ensure_ascii=False))
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(json.dumps(data, ensure_ascii=False))
print('saved', len(data))
