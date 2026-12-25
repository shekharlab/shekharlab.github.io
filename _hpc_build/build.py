#!/usr/bin/env python3
"""Build the password-protected tracker page from an export of the tracker's Google Sheet.

usage: python3 build.py EXPORT_JSON PASSWORD OUT_HTML "SNAPSHOT DATE"

EXPORT_JSON is the saved result of the Google Sheets connector's get_spreadsheet call with
includeGridData true, fields sheets.properties.title and sheets.data.rowData.values.formattedValue,
and ranges covering the tabs Companies, Price matrix, Financials, Raw materials and Market growth.
The page is encrypted with PASSWORD (AES-256-GCM, key from PBKDF2-SHA256) and written to OUT_HTML.
A summary of the key figures is printed as JSON, for writing the covering email.
Needs the 'cryptography' package.
"""
import base64, json, os, statistics, sys

def load_grids(path):
    raw = open(path, encoding='utf-8').read()
    d = json.loads(raw[raw.index('{'):])
    d = d.get('content', d)
    grids = {}
    for sh in d['sheets']:
        rows = []
        for blk in sh.get('data', []):
            for r in blk.get('rowData', []):
                rows.append([c.get('formattedValue', '') for c in r.get('values', [])])
        while rows and not any(rows[-1]):
            rows.pop()
        grids[sh['properties']['title']] = rows
    return grids

def num(s):
    s = str(s).strip()
    if s == '' or s.startswith('#') or s.lower().startswith('loading'):
        return None
    pct = s.endswith('%')
    try:
        v = float(s.replace('%', '').replace(',', ''))
    except ValueError:
        return None
    return v / 100 if pct else v

def table(grid):
    head = grid[0]
    return [dict(zip(head, r + [''] * (len(head) - len(r)))) for r in grid[1:] if r and r[0]]

def summary(grids):
    co = table(grids['Companies'])
    gal = next(c for c in co if c['Company'] == 'Galaxy Surfactants')
    def ranked(field):
        v = sorted([(num(c[field]), c['Company']) for c in co if num(c[field]) is not None])
        return {'down': [{'company': n, 'change': x} for x, n in v[:3]], 'up': [{'company': n, 'change': x} for x, n in v[::-1][:3]],
                'median_others': statistics.median([x for x, n in v if n != 'Galaxy Surfactants'])}
    fin = table(grids['Financials'])
    latest = {}
    for r in fin:
        if r['Company'] not in latest or r['Period end'] > latest[r['Company']]['Period end']:
            latest[r['Company']] = r
    rows = list(latest.values())
    growth = sorted([(num(r['Revenue change YoY']), r['Company'], r['Period']) for r in rows if num(r['Revenue change YoY']) is not None], reverse=True)
    margin = sorted([(num(r['Margin']), r['Company'], r['Period'], r['Profit measure']) for r in rows if num(r['Margin']) is not None], reverse=True)
    g = latest.get('Galaxy Surfactants', {})
    keys = ['Price', 'Quote currency', 'Day change', '1 week', '1 month', '3 months', 'Year to date', '1 year', '3 years', '5 years', 'P/E', 'Market cap (local)', 'Market cap (USD bn)', 'Below 52-week high', 'Last trade']
    return {
        'galaxy_shares': {k: gal.get(k, '') for k in keys},
        'share_price_change': {f: ranked(f) for f in ['1 week', '1 month', '1 year']},
        'galaxy_latest_results': {k: g.get(k, '') for k in ['Period', 'Currency', 'Unit', 'Revenue', 'Revenue change YoY', 'Profit measure', 'Profit', 'Margin', 'Net profit', 'Net profit change YoY', 'Note']},
        'galaxy_rank': {'revenue_growth': next((i + 1 for i, x in enumerate(growth) if x[1] == 'Galaxy Surfactants'), None), 'margin': next((i + 1 for i, x in enumerate(margin) if x[1] == 'Galaxy Surfactants'), None), 'companies_with_growth': len(growth), 'companies_with_margin': len(margin)},
        'revenue_growth_top': [{'company': n, 'period': p, 'growth': x} for x, n, p in growth[:5]],
        'revenue_growth_bottom': [{'company': n, 'period': p, 'growth': x} for x, n, p in growth[-3:]],
        'margin_top': [{'company': n, 'period': p, 'measure': m, 'margin': x} for x, n, p, m in margin[:5]],
        'raw_materials': table(grids['Raw materials']),
        'market_growth': [r for r in table(grids['Market growth']) if r.get('Value growth') or r.get('Volume growth')],
    }

WRAPPER = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive">
<title>Protected page</title>
<style>
html,body{height:100%;margin:0;background:#faf9f5;color:#1a1a18;font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.pp-box{max-width:360px;margin:0 auto;padding:18vh 20px 0}
.pp-box h1{font-family:Georgia,serif;font-weight:400;font-size:26px;margin:0 0 8px}
.pp-box p{color:#5f5e58;font-size:15px;margin:0 0 16px}
.pp-row{display:flex;gap:8px}
.pp-row input{flex:1;min-width:0;font:inherit;font-size:16px;padding:9px 10px;border:1px solid #c9c7bd;border-radius:8px;background:#fff;color:inherit}
.pp-row button{font:inherit;font-size:16px;padding:9px 16px;border:1px solid #1a1a18;border-radius:8px;background:#1a1a18;color:#fff;cursor:pointer}
#pp-msg{min-height:1.4em;margin-top:12px;color:#c0392b}
@media (prefers-color-scheme: dark){html,body{background:#1b1b19;color:#ecebe6}.pp-box p{color:#a9a79d}.pp-row input{background:#242422;border-color:#44443f}.pp-row button{background:#ecebe6;color:#1b1b19;border-color:#ecebe6}#pp-msg{color:#f08070}}
</style>
</head>
<body>
<main class="pp-box">
<h1>Protected page</h1>
<p>Enter the password to open this page.</p>
<form id="pp-form" class="pp-row"><input id="pp-pw" type="password" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" autofocus aria-label="Password"><button type="submit">Open</button></form>
<div id="pp-msg" role="alert"></div>
</main>
<script id="pp-payload" type="application/json">__PAYLOAD__</script>
<script>
(function () {
  var P = JSON.parse(document.getElementById('pp-payload').textContent);
  var msg = document.getElementById('pp-msg');
  function bytes(s) { var bin = atob(s), a = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i); return a; }
  function unlock(pw) {
    if (!window.crypto || !crypto.subtle) { msg.textContent = 'This browser cannot open the page. Try a current version of Chrome, Safari, Edge or Firefox.'; return; }
    msg.style.color = 'inherit'; msg.textContent = 'Opening\u2026';
    crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']).then(function (k) {
      return crypto.subtle.deriveKey({name: 'PBKDF2', salt: bytes(P.salt), iterations: P.iter, hash: 'SHA-256'}, k, {name: 'AES-GCM', length: 256}, false, ['decrypt']);
    }).then(function (key) {
      return crypto.subtle.decrypt({name: 'AES-GCM', iv: bytes(P.iv)}, key, bytes(P.data));
    }).then(function (buf) {
      var html = new TextDecoder().decode(buf);
      document.open(); document.write(html); document.close();
    }).catch(function () { msg.style.color = ''; msg.textContent = 'That password did not work.'; });
  }
  document.getElementById('pp-form').addEventListener('submit', function (e) { e.preventDefault(); var v = document.getElementById('pp-pw').value.trim(); if (v) unlock(v); });
  var m = /[#&]pw=([^&]+)/.exec(location.hash);
  if (m) unlock(decodeURIComponent(m[1]));
})();
</script>
</body>
</html>
'''

def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    export, password, out, snap = sys.argv[1:5]
    grids = load_grids(export)
    need = ['Companies', 'Price matrix', 'Financials', 'Raw materials', 'Market growth']
    missing = [t for t in need if t not in grids or len(grids[t]) < 2]
    if missing:
        sys.exit('The export lacks these tabs or they are empty: ' + ', '.join(missing))
    co = table(grids['Companies'])
    bad = [c['Company'] for c in co if num(c.get('Price', '')) is None]
    if len(co) < 20 or len(bad) > 3:
        sys.exit('Share prices have not loaded for: ' + ', '.join(bad) + '. Wait a minute, export the sheet again and rebuild.')
    if len(grids['Price matrix']) < 100:
        sys.exit('The Price matrix tab has too few rows; export the sheet again and rebuild.')
    data = {'companies': {'values': grids['Companies']}, 'history': {'values': grids['Price matrix']}, 'financials': {'values': grids['Financials']},
            'raw': {'values': grids['Raw materials']}, 'market': {'values': grids['Market growth']}}
    here = os.path.dirname(os.path.abspath(__file__))
    page = open(os.path.join(here, 'template.html'), encoding='utf-8').read()
    page = page.replace('__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')).replace('__SNAPSHOT_DATE__', snap)
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv, iters = os.urandom(16), os.urandom(12), 600000
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iters).derive(password.encode())
    ct = AESGCM(key).encrypt(iv, page.encode('utf-8'), None)
    b = lambda x: base64.b64encode(x).decode()
    payload = json.dumps({'salt': b(salt), 'iv': b(iv), 'iter': iters, 'data': b(ct)})
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, 'w', encoding='utf-8').write(WRAPPER.replace('__PAYLOAD__', payload))
    # Read the written file back and open it with the password, so a broken page is never published.
    back = open(out, encoding='utf-8').read()
    start = back.index('<script id="pp-payload" type="application/json">') + len('<script id="pp-payload" type="application/json">')
    p2 = json.loads(back[start:back.index('</script>', start)])
    k2 = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=base64.b64decode(p2['salt']), iterations=p2['iter']).derive(password.encode())
    opened = AESGCM(k2).decrypt(base64.b64decode(p2['iv']), base64.b64decode(p2['data']), None).decode('utf-8')
    if opened != page or 'Galaxy Surfactants' not in opened or 'Galaxy Surfactants' in back:
        os.remove(out)
        sys.exit('The page failed its check after writing and was removed. Do not publish.')
    s = summary(grids)
    s['page_bytes'] = os.path.getsize(out)
    s['page_check'] = 'opened with the password; no readable data outside the encrypted part'
    print(json.dumps(s, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
