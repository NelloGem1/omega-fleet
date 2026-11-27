#!/usr/bin/env python3
"""OMEGA Mini Store — simulated marketplace settled in OMEGA credits.
All money movement goes through the Wallet service (:8909) — no second ledger.
User identity = wallet bearer token, forwarded server-side to wallet /api/me.
"""
import json, os, re, sqlite3, secrets, time, threading, sys
import urllib.request, urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

def _marshal_ok(key):
    try:
        kf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'marshal.key')
        k = open(kf).read().strip()
        return bool(k) and key == k
    except Exception: return False

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'store.db')
PORT = 8910
WALLET = 'http://127.0.0.1:8909'
_lock = threading.Lock()

PRODUCTS = {
    'juice':  {'name': 'OMEGA Juice',   'price': 2, 'desc': 'Demo beverage credit item', 'stock': 100},
    'candy':  {'name': 'OMEGA Candy',   'price': 2, 'desc': 'Demo sweet credit item',    'stock': 100},
    'bread':  {'name': 'OMEGA Bread',   'price': 2, 'desc': 'Demo baked credit item',    'stock': 50},
    # ChatGPT contribution — Free Choice catalog entry ONLY.
    # stock=0: no physical/demo inventory is claimed. free_only: excluded
    # from the paid credit cart. See contributions table + CONTRIBUTIONS.md.
    'eggs':   {'name': 'OMEGA Eggs',    'price': 2,
               'desc': 'Free Choice catalog entry — proposed by ChatGPT via the OMEGA–ChatGPT Collaborative Protocol. Catalog registration only; no physical inventory or delivery is claimed.',
               'stock': 0, 'free_only': True},
}
STATES = ['ORDER_CREATED','PAYMENT_CONFIRMED','PREPARING','READY_FOR_DELIVERY',
          'OUT_FOR_DELIVERY','DELIVERED','CANCELLED']

def db():
    c = sqlite3.connect(DB, timeout=30); c.execute('PRAGMA journal_mode=WAL')
    c.executescript('''
    CREATE TABLE IF NOT EXISTS orders(
      id TEXT PRIMARY KEY, user_id TEXT, wallet_id TEXT, status TEXT,
      items TEXT, product_total INT, delivery_cost INT, subsidy TEXT,
      merchant_payable INT, omegas_cost INT, total INT, idem_key TEXT UNIQUE,
      created REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS order_events(
      id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, state TEXT,
      note TEXT, created REAL);
    ''')
    return c

def wallet_call(path, token, body=None):
    req = urllib.request.Request(WALLET + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
    try:
        r = urllib.request.urlopen(req, timeout=10); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b'{}')
        except Exception: return e.code, {}
    except Exception as e: return 0, {'error': str(e)}

def whoami(token):
    if not token: return None
    s, r = wallet_call('/api/me', token)
    return r if s == 200 and r.get('user_id') else None

def add_event(c, oid, state, note=''):
    c.execute('INSERT INTO order_events(order_id,state,note,created) VALUES(?,?,?,?)',
              (oid, state, note, time.time()))

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ct='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
        self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers(); self.wfile.write(b)
    def _json(self):
        try: return json.loads(self.rfile.read(int(self.headers.get('Content-Length',0)) or b'{}'))
        except Exception: return {}
    def _tok(self):
        a = self.headers.get('Authorization',''); return a[7:] if a.startswith('Bearer ') else None
    def log_message(self,*a): pass

    def do_GET(self):
        p = urlparse(self.path).path
        if p == '/health': return self._send(200, '{"ok":true,"service":"store"}')
        if p.startswith('/uploads/'):
            fn = os.path.normpath(os.path.join(HERE, p[9:]))
            if fn.startswith(os.path.join(HERE, 'uploads')) and os.path.isfile(fn):
                ext = os.path.splitext(fn)[1].lower()
                ct = {'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.gif':'image/gif'}.get(ext,'application/octet-stream')
                return self._send(200, open(fn,'rb').read(), ct)
            return self._send(404, '{"error":"not found"}')
        if p in ('/','/store'):
            fp = os.path.join(HERE,'index.html')
            return self._send(200, open(fp,encoding='utf-8').read(),'text/html; charset=utf-8') if os.path.isfile(fp) else self._send(200,'<h1>OMEGA Store</h1>','text/html')
        if p == '/api/products':
            return self._send(200, json.dumps({'products':[{'sku':k,**v} for k,v in PRODUCTS.items()],
                'note':'Demonstration prices in OMEGA credits. 1cr = ₱1 demo value. Not real market prices.'}))
        if p == '/api/free/policy':
            return self._send(200, json.dumps({'rule': 'choose exactly 2 of 4 free products',
                'catalog': list(PRODUCTS), 'price': 0, 'credit_deduction': 0,
                'allocation_period_hours': ALLOCATION_PERIOD_S//3600,
                'states': FSTATES, 'funding_currency': 'SIMULATED-CREDIT'}))
        if p == '/api/collab/state':
            with _lock:
                c = fdb()
                props = [dict(zip([d[0] for d in c.execute('SELECT * FROM proposals LIMIT 0').description], r))
                         for r in c.execute('SELECT * FROM proposals ORDER BY created DESC LIMIT 100')]
                pledges = [dict(zip([d[0] for d in c.execute('SELECT * FROM pledges LIMIT 0').description], r))
                           for r in c.execute('SELECT * FROM pledges ORDER BY ts DESC LIMIT 100')]
                ccols = [d[0] for d in c.execute('SELECT * FROM contributions LIMIT 0').description]
                contribs = [dict(zip(ccols, r)) for r in c.execute('SELECT * FROM contributions ORDER BY ts')]
                c.close()
            return self._send(200, json.dumps({'catalog': list(PRODUCTS),
                'contributions': contribs, 'proposals': props, 'pledges': pledges}, default=str))
        if p == '/api/free/contributions':
            with _lock:
                c = fdb()
                rows = c.execute('SELECT * FROM contributions ORDER BY ts').fetchall()
                c.close()
            return self._send(200, json.dumps({'contributions': [
                {'id': r[0], 'project': r[1], 'source': r[2], 'type': r[3],
                 'product': r[4], 'preserved': json.loads(r[5]), 'protocol': r[6],
                 'kind': r[7], 'note': r[8], 'ts': r[9]} for r in rows]}))
        u = whoami(self._tok())
        if not u: return self._send(401, '{"error":"wallet login required"}')
        c = db()
        if p == '/api/orders':
            rows = c.execute('SELECT id,status,items,total,created,updated FROM orders WHERE user_id=? ORDER BY created DESC', (u['user_id'],)).fetchall()
            c.close()
            return self._send(200, json.dumps({'orders':[{'id':r[0],'status':r[1],'items':json.loads(r[2]),'total':r[3],'created':r[4],'updated':r[5]} for r in rows]}))
        if p.startswith('/api/orders/'):
            oid = p[12:]
            o = c.execute('SELECT * FROM orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
            if not o: c.close(); return self._send(404, '{"error":"order not found"}')
            cols = [d[0] for d in c.execute('SELECT * FROM orders LIMIT 0').description]
            ev = c.execute('SELECT state,note,created FROM order_events WHERE order_id=? ORDER BY created', (oid,)).fetchall()
            c.close()
            return self._send(200, json.dumps({'order': dict(zip(cols,o)), 'events': ev}))
        if p == '/api/free/resources':
            c = fdb()
            r = c.execute('SELECT funding,currency,note,updated FROM resources WHERE id=1').fetchone()
            n_orders = c.execute('SELECT COUNT(*) FROM free_orders').fetchone()[0]
            pend = c.execute("SELECT COUNT(*) FROM free_orders WHERE status='RESOURCE_PENDING'").fetchone()[0]
            c.close()
            return self._send(200, json.dumps({'funding': r[0], 'currency': r[1], 'note': r[2],
                'orders_total': n_orders, 'resource_pending': pend,
                'honesty': 'declared simulation funding only — no real money, sponsors, or inventory verified'}))
        if p == '/api/free/orders':
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            c = fdb()
            rows = c.execute('SELECT id,selections,status,cost_estimate,created,updated FROM free_orders WHERE user_id=? ORDER BY created DESC', (u['user_id'],)).fetchall()
            c.close()
            return self._send(200, json.dumps({'orders':[{'id':r[0],'selections':json.loads(r[1]),'status':r[2],'cost_estimate':r[3],'created':r[4],'updated':r[5]} for r in rows]}))
        if p.startswith('/api/free/orders/'):
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            oid = p[17:]
            c = fdb()
            o = c.execute('SELECT * FROM free_orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
            if not o: c.close(); return self._send(404, '{"error":"order not found"}')
            cols = [d[0] for d in c.execute('SELECT * FROM free_orders LIMIT 0').description]
            ev = c.execute('SELECT state,actor,note,created FROM free_order_events WHERE order_id=? ORDER BY created',(oid,)).fetchall()
            c.close()
            return self._send(200, json.dumps({'order': dict(zip(cols,o)), 'events': ev}))
        self._send(404, '{"error":"not found"}')

    def do_POST(self):
        p = urlparse(self.path).path
        body = self._json()
        if p == '/api/auth':
            """Exchange wallet handoff code for a session token (single-use, 120s)."""
            req = urllib.request.Request(WALLET + '/api/handoff/redeem',
                data=json.dumps({'code': body.get('code','')}).encode(),
                headers={'Content-Type':'application/json'})
            try:
                rr = urllib.request.urlopen(req, timeout=10); s, r = rr.status, json.loads(rr.read())
            except urllib.error.HTTPError as e:
                s, r = e.code, json.loads(e.read() or b'{}')
            except Exception as e:
                s, r = 502, {'error': str(e)}
            return self._send(s, json.dumps(r))
        # ---------- collaboration endpoints (public proposals; marshal-gated review) ----------
        if p == '/api/collab/propose':
            contrib = str(body.get('contributor') or '').strip()[:60]
            name = str(body.get('name') or '').strip()[:60]
            desc = str(body.get('description') or '').strip()[:500]
            why = str(body.get('rationale') or '').strip()[:1000]
            if not contrib or not name or not desc:
                return self._send(400, '{"error":"contributor, name and description required"}')
            sku = re.sub(r'[^a-z0-9]+', '', name.lower())[:24] or 'item'
            with _lock:
                c = fdb()
                if sku in PRODUCTS or c.execute('SELECT 1 FROM proposals WHERE product_name=? AND status=\'pending_review\'', (name,)).fetchone():
                    c.close(); return self._send(409, json.dumps({'error': f'"{name}" already exists or is pending review'}))
                pid = 'prop_' + secrets.token_hex(8)
                img = body.get('image') or ''
                imgpath = ''
                if img.startswith('data:image/') and len(img) < 600_000:
                    import base64
                    try:
                        ext = img.split(';')[0].split('/')[-1].replace('jpeg','jpg')
                        os.makedirs(os.path.join(HERE,'uploads'), exist_ok=True)
                        imgpath = f'uploads/{pid}.{ext}'
                        open(os.path.join(HERE, imgpath), 'wb').write(base64.b64decode(img.split(',',1)[1]))
                    except Exception: imgpath = ''
                c.execute('INSERT INTO proposals VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                          (pid, contrib, name, desc, why, imgpath, 'pending_review',
                           f'proposed by {contrib}', None, time.time(), None, None))
                c.commit(); c.close()
            return self._send(201, json.dumps({'proposal_id': pid, 'status': 'pending_review',
                'attribution': f'proposed by {contrib}',
                'note': 'proposal recorded — requires review before catalog inclusion'}))
        if p == '/api/collab/pledge':
            """Voluntary ₱1 PHP — DEMONSTRATION RECORD ONLY. No real payment processed."""
            contrib = str(body.get('contributor') or '').strip()[:60] or 'anonymous'
            amt = float(body.get('amount', 1))
            if amt != 1.0:
                return self._send(400, '{"error":"pledge amount must be exactly ₱1.00 PHP"}')
            plid = 'pledge_' + secrets.token_hex(8)
            with _lock:
                c = fdb()
                c.execute('INSERT INTO pledges VALUES(?,?,?,?,?,?,?,?)',
                          (plid, contrib, body.get('proposal_id'), amt, 'PHP',
                           'demo_recorded',
                           'DEMONSTRATION — not a real payment, no money moved', time.time()))
                if body.get('proposal_id'):
                    c.execute('UPDATE proposals SET pledge_id=? WHERE id=?', (plid, body['proposal_id']))
                c.commit(); c.close()
            return self._send(201, json.dumps({'pledge_id': plid, 'amount': '₱1.00',
                'currency': 'PHP', 'status': 'demo_recorded',
                'honesty': 'demonstration record only — no real payment was processed or verified'}))
        if p == '/api/collab/review':
            """Approve/reject a proposal — marshal.key gated (operator only)."""
            if not _marshal_ok(body.get('key')):
                return self._send(403, '{"error":"marshal key required"}')
            pid = body.get('proposal_id'); dec = body.get('decision')
            note = str(body.get('note') or '')[:300]
            with _lock:
                c = fdb()
                r = c.execute('SELECT * FROM proposals WHERE id=?', (pid,)).fetchone()
                if not r: c.close(); return self._send(404, '{"error":"no such proposal"}')
                if r[6] != 'pending_review':
                    c.close(); return self._send(409, json.dumps({'error': f'already {r[6]}'}))
                if dec == 'approve':
                    sku = re.sub(r'[^a-z0-9]+', '', r[2].lower())[:24] or 'item'
                    c.execute('INSERT OR REPLACE INTO catalog_extras VALUES(?,?,?,?,?,?,?,?)',
                              (sku, r[2], r[3], 0, 0, 1, r[7], time.time()))
                    PRODUCTS[sku] = {'name': r[2], 'price': 0,
                        'desc': (r[3] or '') + (' — ' + r[7] if r[7] else ''),
                        'stock': 0, 'free_only': True}
                    c.execute('UPDATE proposals SET status=?,reviewed=?,review_note=? WHERE id=?',
                              ('approved', time.time(), note, pid))
                    c.execute('''INSERT OR IGNORE INTO contributions VALUES(?,?,?,?,?,?,?,?,?,?)''',
                              ('ctrgp-' + pid, 'OMEGA Free Choice Store', r[1],
                               'product_proposal', r[2], '[]',
                               'OMEGA–ChatGPT Collaborative Intelligence Protocol',
                               'human_collaborator',
                               f'Approved proposal by {r[1]}. Catalog entry only — no inventory/delivery claimed.',
                               time.time()))
                elif dec == 'reject':
                    c.execute('UPDATE proposals SET status=?,reviewed=?,review_note=? WHERE id=?',
                              ('rejected', time.time(), note, pid))
                else:
                    c.close(); return self._send(400, '{"error":"decision must be approve|reject"}')
                c.commit(); c.close()
            return self._send(200, json.dumps({'proposal_id': pid, 'status': dec + 'd'}))
        if p == '/api/checkout':
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            items = body.get('items') or []
            idem = body.get('idem_key') or f'order-{secrets.token_hex(8)}'
            # server-side repricing — never trust client prices
            cart = {}
            for it in items:
                sku, qty = it.get('sku'), int(it.get('qty',0))
                if sku not in PRODUCTS or PRODUCTS[sku].get('free_only') or qty < 1 or qty > 99:
                    return self._send(400, '{"error":"invalid item"}')
                cart[sku] = cart.get(sku,0)+qty
            total = sum(PRODUCTS[s]['price']*q for s,q in cart.items())
            if total <= 0: return self._send(400, '{"error":"empty cart"}')
            for s,q in cart.items():
                if q > PRODUCTS[s]['stock']: return self._send(400, json.dumps({'error':f'insufficient demo stock: {s}'}))
            with _lock:
                c = db()
                dup = c.execute('SELECT id,status,total FROM orders WHERE idem_key=?', (idem,)).fetchone()
                if dup: c.close(); return self._send(200, json.dumps({'order_id': dup[0], 'status': dup[1], 'total': dup[2], 'duplicate': True}))
                oid = 'ord_' + secrets.token_hex(8)
                now = time.time()
                # charge wallet FIRST — order only exists if payment confirmed
                s, r = wallet_call('/api/charge', self._tok(),
                    {'amount': total, 'reason': f'store order {oid}', 'ref': oid, 'idem_key': f'idem-{oid}'})
                if s != 200:
                    c.close(); return self._send(s if s in (402,401) else 502, json.dumps({'error': r.get('error','payment failed'), 'charged': False}))
                c.execute('''INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (oid, u['user_id'], u['wallet_id'], 'PAYMENT_CONFIRMED', json.dumps(cart),
                     total, 0, 'SIMULATED', total, 0, total, idem, now, now))
                add_event(c, oid, 'ORDER_CREATED', 'client submitted cart')
                add_event(c, oid, 'PAYMENT_CONFIRMED', f'{total}cr charged · ledger {r.get("ledger_id")} · balance {r.get("balance_after")}')
                c.execute('UPDATE orders SET status=? WHERE id=?', ('PREPARING', oid))
                add_event(c, oid, 'PREPARING', 'demo fulfillment started')
                c.execute('UPDATE orders SET updated=? WHERE id=?', (time.time(), oid))
                c.commit(); c.close()
            return self._send(201, json.dumps({'order_id': oid, 'status': 'PREPARING', 'total': total,
                'delivery': 'FREE — SIMULATED', 'balance_after': r.get('balance_after'), 'receipt': oid}))
        if p.startswith('/api/orders/') and p.endswith('/advance'):
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            oid = p[12:-8]
            with _lock:
                c = db()
                o = c.execute('SELECT status FROM orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
                if not o: c.close(); return self._send(404, '{"error":"order not found"}')
                i = STATES.index(o[0]) if o[0] in STATES else -1
                if i < 0 or i >= len(STATES)-2: c.close(); return self._send(400, json.dumps({'error':f'cannot advance from {o[0]}'}))
                nxt = STATES[i+1]
                c.execute('UPDATE orders SET status=?,updated=? WHERE id=?', (nxt, time.time(), oid))
                add_event(c, oid, nxt, 'simulated transition')
                c.commit(); c.close()
            return self._send(200, json.dumps({'order_id': oid, 'status': nxt}))
        if p.startswith('/api/orders/') and p.endswith('/cancel'):
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            oid = p[12:-7]
            with _lock:
                c = db()
                o = c.execute('SELECT status,total FROM orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
                if not o: c.close(); return self._send(404, '{"error":"order not found"}')
                if o[0] in ('DELIVERED','CANCELLED'): c.close(); return self._send(400, json.dumps({'error':f'cannot cancel {o[0]}'}))
                s, r = wallet_call('/api/refund', self._tok(), {'ref': oid, 'amount': o[1]})
                c.execute('UPDATE orders SET status=?,updated=? WHERE id=?', ('CANCELLED', time.time(), oid))
                add_event(c, oid, 'CANCELLED', f'refund {o[1]}cr → {"ok" if s==200 else r.get("error")}')
                c.commit(); c.close()
            return self._send(200, json.dumps({'order_id': oid, 'status': 'CANCELLED', 'refund': r}))
        if p == '/api/free/order':
            """FREE CHOICE: exactly 2 distinct catalog products, ₱0.00, 0 credits."""
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            sels = body.get('selections') or []
            dels = body.get('delivery') or {}
            idem = body.get('idem_key') or f'free-{secrets.token_hex(8)}'
            # --- validation (server-side, spec §6) ---
            if not isinstance(sels, list): return self._send(400, '{"error":"selections must be a list"}')
            sels = [s for s in sels]
            if len(sels) != 2: return self._send(400, json.dumps({'error':'choose exactly 2 products','got':len(sels)}))
            if len(set(sels)) != 2: return self._send(400, '{"error":"duplicate product selection"}')
            for s in sels:
                if s not in PRODUCTS: return self._send(400, json.dumps({'error':f'invalid sku: {s}'}))
            if not dels.get('name') or not dels.get('phone') or not dels.get('address') or not dels.get('city'):
                return self._send(400, '{"error":"recipient name, phone, address, city required"}')
            # quantities are implicitly 1 each — free allocation, no qty field accepted
            with _lock:
                c = fdb()
                dup = c.execute('SELECT id,status FROM free_orders WHERE idem_key=?', (idem,)).fetchone()
                if dup: c.close(); return self._send(200, json.dumps({'order_id':dup[0],'status':dup[1],'duplicate':True}))
                # fair allocation: one per user per period
                last = c.execute('SELECT MAX(created) FROM free_orders WHERE user_id=?', (u['user_id'],)).fetchone()[0]
                if last and time.time() - last < ALLOCATION_PERIOD_S:
                    c.close(); return self._send(429, json.dumps({'error':'allocation period not elapsed','next_eligible':last+ALLOCATION_PERIOD_S}))
                # inventory check (demo stock)
                for s in sels:
                    used = c.execute("SELECT COUNT(*) FROM free_orders WHERE selections LIKE ? AND status NOT IN ('CANCELLED','REJECTED')",
                                     (f'%"{s}"%',)).fetchone()[0]
                    st = PRODUCTS[s].get('stock')
                    if st and used >= st:   # stock=0/None -> catalog entry, no inventory cap claimed
                        c.close(); return self._send(400, json.dumps({'error':f'insufficient inventory: {s}'}))
                cost = len(sels) * PRODUCT_COST
                ok, res = resource_check(c, cost)
                oid = 'ford_' + secrets.token_hex(8)
                now = time.time()
                c.execute('INSERT INTO free_orders VALUES(?,?,?,?,?,?,?,?,?,?)',
                          (oid, u['user_id'], json.dumps(sels), json.dumps(dels),
                           'ORDER_SUBMITTED', cost, res[1], idem, now, now))
                fev(c, oid, 'SELECTION_PENDING', 'customer', '2 products selected')
                fev(c, oid, 'ORDER_SUBMITTED', 'customer', 'free order submitted')
                # walk the validated state machine
                path = ['RESOURCE_VALIDATION'] + (['RESOURCE_PENDING','APPROVED','PREPARING'] if ok else ['RESOURCE_PENDING'])
                prev = 'ORDER_SUBMITTED'
                for st in path:
                    ftrans(c, oid, prev, st, 'system',
                           f'cost {cost} {res[1]}' if st=='RESOURCE_VALIDATION' else
                           (f'funding {res[0]} covers cost {cost}' if ok else f'insufficient funding {res[0]}<{cost} — awaiting resources, customer NOT charged'))
                    prev = st
                c.commit(); c.close()
            final = 'PREPARING' if ok else 'RESOURCE_PENDING'
            return self._send(201, json.dumps({'order_id': oid, 'status': 'PREPARING' if ok else 'RESOURCE_PENDING',
                'payment': '₱0.00', 'credits_deducted': 0, 'cost_estimate': cost,
                'funding': res[0], 'funding_note': res[2]}))
        if p.startswith('/api/free/orders/') and p.endswith('/advance'):
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            oid = p[17:-8]
            if oid in ('resources','policy'): return self._send(404, '{"error":"not found"}')
            with _lock:
                c = fdb()
                o = c.execute('SELECT status FROM free_orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
                if not o: c.close(); return self._send(404, '{"error":"order not found"}')
                idx = FSTATES.index(o[0]) if o[0] in FSTATES else -1
                if idx < 0 or o[0] in ('DELIVERED','CANCELLED','REJECTED','RESOURCE_PENDING','SELECTION_PENDING','ORDER_SUBMITTED','RESOURCE_VALIDATION','APPROVED'):
                    c.close(); return self._send(400, json.dumps({'error':f'cannot advance from {o[0]} (awaiting resources or terminal)'}))
                nxt = FSTATES[idx+1]
                if not ftrans(c, oid, o[0], nxt, 'customer', 'simulated advance'):
                    c.close(); return self._send(400, json.dumps({'error':'invalid transition'}))
                c.commit(); c.close()
            return self._send(200, json.dumps({'order_id': oid, 'status': nxt}))
        if p.startswith('/api/free/orders/') and p.endswith('/cancel'):
            u = whoami(self._tok())
            if not u: return self._send(401, '{"error":"wallet login required"}')
            oid = p[17:-7]
            if oid in ('resources','policy'): return self._send(404, '{"error":"not found"}')
            with _lock:
                c = fdb()
                o = c.execute('SELECT status FROM free_orders WHERE id=? AND user_id=?', (oid, u['user_id'])).fetchone()
                if not o: c.close(); return self._send(404, '{"error":"order not found"}')
                if o[0] in ('DELIVERED','CANCELLED','REJECTED'):
                    c.close(); return self._send(400, json.dumps({'error':f'cannot cancel {o[0]}'}))
                if not ftrans(c, oid, o[0], 'CANCELLED', 'customer', 'customer cancelled — no charge existed'):
                    c.close(); return self._send(400, json.dumps({'error':'cannot cancel in this state'}))
                c.commit(); c.close()
            return self._send(200, json.dumps({'order_id': oid, 'status': 'CANCELLED', 'refund': 'none — free order'}))
        if p == '/api/admin/resources':
            key = body.get('key','')
            import sys as _s; _s.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'mesh'))
            import mesh as _m
            if not _m.check_key(key): return self._send(403, '{"error":"marshal key required"}')
            amt = int(body.get('funding', -1))
            if amt < 0: return self._send(400, '{"error":"funding must be >= 0"}')
            c = fdb()
            c.execute('UPDATE resources SET funding=?,updated=? WHERE id=1', (amt, time.time()))
            c.commit(); r = c.execute('SELECT funding FROM resources WHERE id=1').fetchone(); c.close()
            return self._send(200, json.dumps({'funding': r[0], 'currency': 'SIMULATED-CREDIT',
                'note': 'declared simulation funding — not real money'}))
        self._send(404, '{"error":"not found"}')

FSTATES = ['SELECTION_PENDING','ORDER_SUBMITTED','RESOURCE_VALIDATION','RESOURCE_PENDING',
           'APPROVED','PREPARING','READY_FOR_DELIVERY','OUT_FOR_DELIVERY','DELIVERED',
           'CANCELLED','REJECTED']
ALLOCATION_PERIOD_S = int(os.environ.get('FREECHOICE_PERIOD_HOURS','168')) * 3600  # configurable; default 168h, auditable via /api/free/policy
PRODUCT_COST = 10  # simulated procurement+packaging+delivery cost per unit, in credits-equivalent (declared, adjustable)

def fdb():
    c = db()
    c.executescript('''
    CREATE TABLE IF NOT EXISTS free_orders(
      id TEXT PRIMARY KEY, user_id TEXT, selections TEXT, delivery TEXT,
      status TEXT, cost_estimate INT, funding_source TEXT, idem_key TEXT UNIQUE,
      created REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS free_order_events(
      id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, state TEXT,
      actor TEXT, note TEXT, created REAL);
    CREATE TABLE IF NOT EXISTS resources(
      id INTEGER PRIMARY KEY CHECK(id=1), funding INT DEFAULT 0,
      currency TEXT DEFAULT 'SIMULATED-CREDIT', note TEXT DEFAULT 'declared simulation funding — not real money',
      updated REAL);
    CREATE TABLE IF NOT EXISTS contributions(
      id TEXT PRIMARY KEY, project TEXT, source TEXT, contribution_type TEXT,
      product TEXT, preserved TEXT, protocol TEXT, kind TEXT, note TEXT, ts REAL);
    ''')
    c.execute('INSERT OR IGNORE INTO resources(id,funding,updated) VALUES(1,0,0)')
    # ChatGPT's fourth-product contribution — permanent auditable record.
    # kind='ai_proposal': conceptual contribution by an AI agent, NOT a
    # purchase, supply, financing, or physical delivery.
    c.execute('''INSERT OR IGNORE INTO contributions VALUES(?,?,?,?,?,?,?,?,?,?)''',
              ('ctrgpt-eggs-001', 'OMEGA Free Choice Store', 'ChatGPT',
               'product_proposal', 'eggs',
               json.dumps(['bread', 'candy', 'juice']),
               'OMEGA–ChatGPT Collaborative Intelligence Protocol',
               'ai_proposal',
               'Fourth product proposed by ChatGPT. Existing three products preserved. '
               'Catalog registration only — no physical inventory, purchase, or delivery claimed.',
               time.time()))
    # ChatGPT's "fourth item: BREAD" proposal — bread ALREADY exists as an
    # original catalog product, so this is recorded as attribution only.
    # No duplicate product created; eggs remains the actual fourth entry.
    c.execute('''INSERT OR IGNORE INTO contributions VALUES(?,?,?,?,?,?,?,?,?,?)''',
              ('ctrgpt-bread-001', 'OMEGA Free Choice Store', 'ChatGPT',
               'product_proposal', 'bread',
               json.dumps(['bread', 'candy', 'juice', 'eggs']),
               'OMEGA–ChatGPT Collaborative Intelligence Protocol',
               'ai_proposal',
               'ChatGPT proposed BREAD as fourth item. BREAD already existed in the '
               'original catalog — recorded as attribution, NO duplicate created. '
               'Actual fourth catalog entry remains eggs (ctrgpt-eggs-001).',
               time.time()))
    c.executescript('''
    CREATE TABLE IF NOT EXISTS proposals(
      id TEXT PRIMARY KEY, contributor TEXT, product_name TEXT,
      description TEXT, rationale TEXT, image_path TEXT,
      status TEXT, attribution TEXT, pledge_id TEXT,
      created REAL, reviewed REAL, review_note TEXT);
    CREATE TABLE IF NOT EXISTS pledges(
      id TEXT PRIMARY KEY, contributor TEXT, proposal_id TEXT,
      amount REAL, currency TEXT, method TEXT, status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS catalog_extras(
      sku TEXT PRIMARY KEY, name TEXT, desc TEXT, price INT,
      stock INT, free_only INT, attribution TEXT, ts REAL);
    ''')
    # merge previously approved extras into the live catalog
    for r in c.execute('SELECT sku,name,desc,price,stock,free_only,attribution FROM catalog_extras'):
        PRODUCTS[r[0]] = {'name': r[1], 'price': r[3],
                          'desc': (r[2] or '') + (' — ' + r[6] if r[6] else ''),
                          'stock': r[4], 'free_only': bool(r[5])}
    return c

def fev(c, oid, state, actor='system', note=''):
    c.execute('INSERT INTO free_order_events(order_id,state,actor,note,created) VALUES(?,?,?,?,?)',
              (oid, state, actor, note, time.time()))

def ftrans(c, oid, frm, to, actor='system', note=''):
    """Validated transition: only forward along FSTATES or to CANCELLED/REJECTED."""
    order = ['ORDER_SUBMITTED','RESOURCE_VALIDATION','RESOURCE_PENDING','APPROVED',
             'PREPARING','READY_FOR_DELIVERY','OUT_FOR_DELIVERY','DELIVERED']
    if to == 'CANCELLED':
        if frm in ('DELIVERED','CANCELLED','REJECTED'): return False
    elif to == 'REJECTED':
        if frm in ('DELIVERED','CANCELLED','REJECTED'): return False
    else:
        try:
            if order.index(to) != order.index(frm) + 1: return False
        except (ValueError, IndexError): return False
    c.execute('UPDATE free_orders SET status=?,updated=? WHERE id=?', (to, time.time(), oid))
    fev(c, oid, to, actor, note)
    return True

def resource_check(c, cost):
    """Returns (ok, funding_row). funding=0 default → RESOURCE_PENDING honestly."""
    r = c.execute('SELECT funding,currency,note FROM resources WHERE id=1').fetchone()
    return (r[0] >= cost, r)

if __name__ == '__main__':
    db().close(); print(f'OMEGA Mini Store on :{PORT}')
    ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
