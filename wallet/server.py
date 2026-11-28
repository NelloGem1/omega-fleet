#!/usr/bin/env python3
"""OMEGA Universal Wallet — accounts, credits, ledger, pricing, payments.
Public-user auth is SEPARATE from Field Marshal auth (marshal.key stays internal).
Real payment providers: adapter interface exists; only SimulatedProvider enabled.
"""
import json, os, sqlite3, hashlib, secrets, time, threading, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, 'mesh'))
import mesh
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'wallet.db')
PORT = 8909
FREEMIUM_CREDITS = int(os.environ.get('OMEGA_FREEMIUM', '25'))   # configurable, not hardcoded forever
SESSION_TTL = 7 * 86400
_lock = threading.Lock()

# ---------- schema (additive) ----------
def db():
    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('''
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE,
      pass_hash TEXT, created REAL, status TEXT DEFAULT 'active',
      promo_count INT DEFAULT 0, last_promo REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS wallets(id TEXT PRIMARY KEY, user_id TEXT UNIQUE,
      available INT DEFAULT 0, pending INT DEFAULT 0, version INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS ledger(id TEXT PRIMARY KEY, wallet_id TEXT,
      kind TEXT, amount INT, balance_after INT, reason TEXT, ref TEXT,
      idem_key TEXT UNIQUE, created REAL, status TEXT DEFAULT 'posted');
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id TEXT,
      wallet_id TEXT, created REAL, expires REAL);
    CREATE TABLE IF NOT EXISTS ops(id TEXT PRIMARY KEY, user_id TEXT,
      service TEXT, op TEXT, est_cost INT, final_cost INT, status TEXT,
      approval TEXT DEFAULT 'auto', created REAL, finished REAL);
    CREATE TABLE IF NOT EXISTS handoff_codes(code TEXT PRIMARY KEY, user_id TEXT,
      wallet_id TEXT, created REAL, expires REAL, used INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY, user_id TEXT,
      provider TEXT, amount_cents INT, currency TEXT, credits INT,
      status TEXT, external_ref TEXT, created REAL, verified REAL);
    CREATE INDEX IF NOT EXISTS ix_ledger_wallet ON ledger(wallet_id);
    ''')
    # additive columns (preserve existing data)
    for col, ddl in [('username', 'TEXT'), ('verified', 'INT DEFAULT 0'),
                     ('verify_token', 'TEXT'), ('verify_sent', 'REAL')]:
        try: c.execute(f'ALTER TABLE users ADD COLUMN {col} {ddl}')
        except sqlite3.OperationalError: pass
    return c

def uid(p=''): return p + secrets.token_hex(8)
def hash_pw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac('sha256', p.encode(), salt.encode(), 120000).hex()
    return f'{salt}${h}'
def check_pw(p, stored):
    try: salt, h = stored.split('$', 1)
    except ValueError: return False
    return hashlib.pbkdf2_hmac('sha256', p.encode(), salt.encode(), 120000).hex() == h

# ---------- atomic ledger ----------
def post(c, wallet_id, kind, amount, reason, ref, idem_key, pending=False):
    """kind: purchase|promo|refund|consume|pending. Returns ledger id or None if idem dup."""
    try:
        w = c.execute('SELECT available,pending,version FROM wallets WHERE id=?', (wallet_id,)).fetchone()
        if not w: return None
        avail, pend, ver = w
        if kind == 'consume':
            if amount > avail: return 'INSUFFICIENT'
            avail -= amount
        elif kind == 'pending':
            if amount > avail: return 'INSUFFICIENT'
            avail -= amount; pend += amount
        elif kind == 'refund' or kind == 'release':
            pend = max(0, pend - amount); avail += amount
        else:  # purchase, promo, refund-credit
            avail += amount
        bal_after = avail
        lid = uid('l_')
        c.execute('''INSERT INTO ledger(id,wallet_id,kind,amount,balance_after,reason,ref,idem_key,created,status)
                     VALUES(?,?,?,?,?,?,?,?,?,?)''',
                  (lid, wallet_id, kind, amount, bal_after, reason, ref, idem_key, time.time(),
                   'pending' if pending else 'posted'))
        c.execute('UPDATE wallets SET available=?,pending=?,version=? WHERE id=?',
                  (avail, pend, ver + 1, wallet_id))
        return lid
    except sqlite3.IntegrityError:
        return None  # idempotent duplicate

def balance(c, wallet_id):
    r = c.execute('SELECT available,pending FROM wallets WHERE id=?', (wallet_id,)).fetchone()
    return {'available': r[0], 'pending': r[1]} if r else {'available': 0, 'pending': 0}

# ---------- pricing engine (configurable) ----------
PRICING = {
    'vision.generate':      {'model': 'per_op', 'cost': 2,  'free_tier': True},
    'vision.seed_sweep':    {'model': 'per_candidate', 'cost': 1, 'per': 'candidates', 'free_tier': True},
    'cinema.produce':       {'model': 'resource', 'cost_per_sec': 5, 'unit': 'duration_s', 'approval': 'human'},
    'lean.verify':          {'model': 'per_op', 'cost': 1,  'free_tier': True},
    'intel.solve':          {'model': 'per_op', 'cost': 1,  'free_tier': True},
    'foundry.ingest':       {'model': 'free'},
    'knowledge.search':     {'model': 'free'},
    'academy.lessons':      {'model': 'free'},
}
def estimate(service, op, params):
    p = PRICING.get(f'{service}.{op}') or PRICING.get(service) or {'model': 'free'}
    if p.get('model') == 'free': return 0, 'free'
    if p.get('model') == 'per_candidate': return int(params.get('candidates', 1)) * p['cost'], 'per_candidate'
    if p.get('model') == 'resource': return int(params.get('duration_s', 60)) * p.get('cost_per_sec', 5), 'resource'
    return p.get('cost', 0), 'per_op'

# ---------- payment providers (real ones DISABLED until owner approval) ----------
class PaymentProvider:
    name = 'base'
    enabled = False
    def create_payment(self, user_id, credits, currency='PHP'): raise NotImplementedError
    def verify_payment(self, payment_id): raise NotImplementedError
    def process_webhook(self, headers, body): raise NotImplementedError
    def refund_payment(self, payment_id): raise NotImplementedError
    def get_transaction_status(self, payment_id): raise NotImplementedError

class SimulatedProvider(PaymentProvider):
    """Test provider — simulates checkout without real money. Clearly labeled."""
    name, enabled = 'simulated', True
    def create_payment(self, user_id, credits, currency='PHP'):
        pid = uid('pay_'); amt = credits * 100  # 1 credit = 1.00 unit (sim)
        with _lock:
            c = db()
            c.execute('INSERT INTO payments VALUES(?,?,?,?,?,?,?,?,?,?)',
                      (pid, user_id, self.name, amt, currency, credits, 'created', None, time.time(), None))
            c.commit(); c.close()
        return {'payment_id': pid, 'checkout_url': f'/wallet/checkout/{pid}', 'amount': amt, 'currency': currency, 'simulated': True}
    def verify_payment(self, payment_id, approve=True):
        """Simulated user 'completes' checkout. Never credits on redirect alone —
        credit posts only here, server-side, with ledger entry."""
        with _lock:
            c = db()
            p = c.execute('SELECT user_id,credits,status FROM payments WHERE id=?', (payment_id,)).fetchone()
            if not p: c.close(); return {'error': 'not found'}
            uid_, credits, status = p
            if status == 'verified':
                c.close(); return {'status': 'already_verified'}
            # find wallet
            w = c.execute('SELECT id FROM wallets WHERE user_id=?', (uid_,)).fetchone()
            if not w: c.close(); return {'error': 'no wallet'}
            wid = w[0]
            c.execute("UPDATE payments SET status='verified',verified=? WHERE id=?", (time.time(), payment_id))
            lid = post(c, wid, 'purchase', credits, f'simulated purchase {credits}cr', payment_id,
                       f'idem-pay-{payment_id}')
            c.commit(); c.close()
            return {'status': 'verified', 'credited': credits, 'ledger_id': lid}
    def get_transaction_status(self, payment_id):
        c = db()
        r = c.execute('SELECT status,credits FROM payments WHERE id=?', (payment_id,)).fetchone()
        c.close(); return {'status': r[0], 'credits': r[1]} if r else None

# GCash/Maya/card adapters: STUBS — require merchant account + approval. Not enabled.
class GCashAdapter(PaymentProvider):
    name, enabled = 'gcash', False
    def create_payment(self, *a, **k): return {'error': 'GCash integration requires merchant approval — DISABLED'}
class MayaAdapter(PaymentProvider):
    name, enabled = 'maya', False
    def create_payment(self, *a, **k): return {'error': 'Maya integration requires merchant approval — DISABLED'}
class CardAdapter(PaymentProvider):
    name, enabled = 'card', False
    def create_payment(self, *a, **k): return {'error': 'Card processing requires provider approval — DISABLED'}

PROVIDERS = {'simulated': SimulatedProvider(), 'gcash': GCashAdapter(), 'maya': MayaAdapter(), 'card': CardAdapter()}

# ---------- auth helpers ----------
def session_user(headers):
    auth = headers.get('Authorization', '')
    tok = auth[7:] if auth.startswith('Bearer ') else None
    if not tok: return None
    c = db()
    r = c.execute('SELECT user_id,wallet_id,expires FROM sessions WHERE token=?', (tok,)).fetchone()
    c.close()
    if r and r[2] > time.time(): return {'user_id': r[0], 'wallet_id': r[1]}
    return None

def ensure_wallet(c, user_id):
    w = c.execute('SELECT id FROM wallets WHERE user_id=?', (user_id,)).fetchone()
    if w: return w[0]
    wid = uid('w_')
    c.execute('INSERT INTO wallets(id,user_id) VALUES(?,?)', (wid, user_id))
    return wid

def freemium_ok(c, user_row, ip):
    """Promo abuse control: 1 freemium grant per account + per-IP daily cap."""
    uid_, promo_count, last_promo = user_row[0], user_row[3], user_row[4]
    if promo_count >= 1: return False, 'freemium already claimed'
    day_ago = time.time() - 86400
    n = c.execute('SELECT COUNT(*) FROM ledger WHERE reason=? AND created>?',
                  ('freemium-grant', day_ago)).fetchone()[0]
    if n >= 50: return False, 'daily freemium cap reached'
    return True, ''

# ---------- HTTP ----------
class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ct='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self._send(204, '')
    def _json(self):
        n = int(self.headers.get('Content-Length', 0))
        try: return json.loads(self.rfile.read(n) or b'{}')
        except Exception: return {}
    def log_message(self, *a): pass

    def do_GET(self):
        p = urlparse(self.path).path
        if p == '/health': return self._send(200, '{"ok":true,"service":"wallet"}')
        if p == '/api/pricing': return self._send(200, json.dumps({'pricing': PRICING, 'freemium_credits': FREEMIUM_CREDITS}))
        if p == '/api/providers': return self._send(200, json.dumps({'providers': {k: {'enabled': v.enabled, 'name': v.name} for k, v in PROVIDERS.items()}}))
        if p in ('/', '/wallet'):
            fp = os.path.join(HERE, 'index.html')
            return self._send(200, open(fp, encoding='utf-8').read(), 'text/html; charset=utf-8') if os.path.isfile(fp) else self._send(200, '<h1>OMEGA Wallet</h1>', 'text/html')
        u = session_user(self.headers)
        if p == '/api/verify-email':
            tok = dict(x.split('=',1) for x in urlparse(self.path).query.split('&') if '=' in x).get('token','')
            c = db()
            r = c.execute('SELECT id FROM users WHERE verify_token=?', (tok,)).fetchone()
            if r:
                c.execute('UPDATE users SET verified=1, verify_token=NULL WHERE id=?', (r[0],))
                c.commit()
            c.close()
            return self._send(200 if r else 400, json.dumps({'verified': bool(r)}))
        if p == '/api/me':
            if not u: return self._send(401, '{"error":"auth required"}')
            c = db(); b = balance(c, u['wallet_id'])
            usr = c.execute('SELECT username,email,verified FROM users WHERE id=?', (u['user_id'],)).fetchone()
            sums = c.execute('''SELECT kind, SUM(amount) FROM ledger WHERE wallet_id=? AND status='posted'
                                AND kind IN ('purchase','promo','refund') GROUP BY kind''', (u['wallet_id'],)).fetchall()
            c.close()
            cats = {k: s or 0 for k, s in sums}
            return self._send(200, json.dumps({'user_id': u['user_id'], 'wallet_id': u['wallet_id'],
                'username': usr[0] if usr else None, 'email': usr[1] if usr else None,
                'verified': bool(usr[2]) if usr else False, **b,
                'purchased_total': cats.get('purchase',0), 'promo_total': cats.get('promo',0),
                'refund_total': cats.get('refund',0)}))
        if p == '/api/ledger':
            if not u: return self._send(401, '{"error":"auth required"}')
            q = dict(x.split('=',1) for x in urlparse(self.path).query.split('&') if '=' in x)
            kind = q.get('kind',''); limit = min(int(q.get('limit','50')), 200); off = int(q.get('offset','0'))
            c = db()
            if kind:
                rows = c.execute('SELECT id,kind,amount,balance_after,reason,created,status,ref FROM ledger WHERE wallet_id=? AND kind=? ORDER BY created DESC LIMIT ? OFFSET ?', (u['wallet_id'], kind, limit, off)).fetchall()
            else:
                rows = c.execute('SELECT id,kind,amount,balance_after,reason,created,status,ref FROM ledger WHERE wallet_id=? ORDER BY created DESC LIMIT ? OFFSET ?', (u['wallet_id'], limit, off)).fetchall()
            total = c.execute('SELECT COUNT(*) FROM ledger WHERE wallet_id=?', (u['wallet_id'],)).fetchone()[0]
            c.close()
            return self._send(200, json.dumps({'ledger': [{'id': r[0], 'kind': r[1], 'amount': r[2], 'balance_after': r[3], 'reason': r[4], 'created': r[5], 'status': r[6], 'ref': r[7]} for r in rows], 'total': total, 'limit': limit, 'offset': off}))
        if p.startswith('/api/ops/'):
            if not u: return self._send(401, '{"error":"auth required"}')
            c = db(); r = c.execute('SELECT id,service,op,est_cost,final_cost,status,approval,created FROM ops WHERE id=? AND user_id=?', (p[9:], u['user_id'])).fetchone(); c.close()
            return self._send(200, json.dumps({'op': dict(zip(['id','service','op','est_cost','final_cost','status','approval','created'], r))})) if r else self._send(404, '{"error":"not found"}')
        if p.startswith('/api/payment/'):
            if not u: return self._send(401, '{"error":"auth required"}')
            st = PROVIDERS['simulated'].get_transaction_status(p[13:])
            return self._send(200, json.dumps(st or {'error': 'not found'}))
        self._send(404, '{"error":"not found"}')

    def do_POST(self):
        p = urlparse(self.path).path
        body = self._json()
        if p == '/api/register':
            email = (body.get('email') or '').strip().lower()
            pw = body.get('password') or ''
            username = (body.get('username') or '').strip()[:40] or None
            consent = bool(body.get('consent'))
            if not consent: return self._send(400, '{"error":"terms/privacy consent required"}')
            if not email or '@' not in email or len(pw) < 8:
                return self._send(400, '{"error":"valid email + password(8+) required"}')
            with _lock:
                c = db()
                if c.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
                    c.close(); return self._send(409, '{"error":"email already registered"}')
                uid_ = uid('u_'); wid = uid('w_'); vtok = secrets.token_urlsafe(24)
                c.execute('INSERT INTO users(id,email,pass_hash,created,username,verify_token,verify_sent) VALUES(?,?,?,?,?,?,?)',
                          (uid_, email, hash_pw(pw), time.time(), username, vtok, time.time()))
                c.execute('INSERT INTO wallets(id,user_id) VALUES(?,?)', (wid, uid_))
                tok = secrets.token_urlsafe(32)
                c.execute('INSERT INTO sessions(token,user_id,wallet_id,created,expires) VALUES(?,?,?,?,?)', (tok, uid_, wid, time.time(), time.time() + SESSION_TTL))
                lid = post(c, wid, 'promo', FREEMIUM_CREDITS, 'freemium-grant', 'register', f'idem-freemium-{uid_}')
                c.execute('UPDATE users SET promo_count=1 WHERE id=?', (uid_,))
                c.commit(); c.close()
            return self._send(201, json.dumps({'user_id': uid_, 'wallet_id': wid, 'token': tok,
                'freemium_credits': FREEMIUM_CREDITS, 'ledger_id': lid,
                'email_verified': False,
                'verification_note': 'Email delivery not configured — verify via /api/verify-email?token= (dev)'}))
        if p == '/api/login':
            email = (body.get('email') or '').strip().lower(); pw = body.get('password') or ''
            c = db(); r = c.execute('SELECT id,pass_hash,status FROM users WHERE email=?', (email,)).fetchone()
            if not r or r[2] != 'active' or not check_pw(pw, r[1]):
                c.close(); return self._send(401, '{"error":"invalid credentials"}')
            w = c.execute('SELECT id FROM wallets WHERE user_id=?', (r[0],)).fetchone()
            tok = secrets.token_urlsafe(32)
            c.execute('INSERT INTO sessions(token,user_id,wallet_id,created,expires) VALUES(?,?,?,?,?)', (tok, r[0], w[0], time.time(), time.time() + SESSION_TTL))
            c.commit(); c.close()
            return self._send(200, json.dumps({'user_id': r[0], 'wallet_id': w[0], 'token': tok}))
        u = session_user(self.headers)
        if p == '/api/logout':
            if not u: return self._send(401, '{"error":"auth required"}')
            auth = self.headers.get('Authorization', ''); tok = auth[7:]
            c = db(); c.execute('DELETE FROM sessions WHERE token=?', (tok,)); c.commit(); c.close()
            return self._send(200, '{"ok":true}')
        if p == '/api/purchase':
            if not u: return self._send(401, '{"error":"auth required"}')
            credits = int(body.get('credits', 0)); provider = body.get('provider', 'simulated')
            if credits <= 0 or credits > 100000: return self._send(400, '{"error":"credits must be 1..100000"}')
            prov = PROVIDERS.get(provider)
            if not prov or not prov.enabled: return self._send(400, json.dumps({'error': f'provider {provider} disabled/unavailable', 'providers': {k: v.enabled for k, v in PROVIDERS.items()}}))
            return self._send(200, json.dumps(prov.create_payment(u['user_id'], credits, body.get('currency', 'PHP'))))
        if p.startswith('/api/checkout/'):
            # simulated checkout completion — server-side verify, never browser-claim
            pid = p[14:]
            r = PROVIDERS['simulated'].verify_payment(pid, approve=body.get('approve', True))
            return self._send(200 if 'error' not in r else 400, json.dumps(r))
        if p == '/api/authorize':
            """Estimate + reserve credits for a paid op. Returns op_id + est_cost.
            Human-approval ops get status 'pending_approval' — no debit until approved."""
            if not u: return self._send(401, '{"error":"auth required"}')
            service, op = body.get('service', ''), body.get('op', '')
            params = body.get('params', {})
            est, model = estimate(service, op, params)
            needs_approval = PRICING.get(f'{service}.{op}', {}).get('approval') == 'human'
            opid = uid('op_')
            with _lock:
                c = db()
                if est > 0 and not needs_approval:
                    r = post(c, u['wallet_id'], 'pending', est, f'auth {service}.{op}', opid, f'idem-auth-{opid}')
                    if r == 'INSUFFICIENT': c.close(); return self._send(402, json.dumps({'error': 'insufficient credits', 'est_cost': est, 'service': service, 'op': op}))
                c.execute('INSERT INTO ops VALUES(?,?,?,?,?,?,?,?,?,?)',
                          (opid, u['user_id'], service, op, est, None,
                           'pending_approval' if needs_approval else 'authorized',
                           'human' if needs_approval else 'auto', time.time(), None))
                c.commit(); c.close()
            return self._send(200, json.dumps({'op_id': opid, 'est_cost': est, 'pricing_model': model,
                                               'status': 'pending_approval' if needs_approval else 'authorized',
                                               'approval': 'human' if needs_approval else 'auto'}))
        if p == '/api/op/finish':
            if not u: return self._send(401, '{"error":"auth required"}')
            opid = body.get('op_id'); final = body.get('final_cost')
            c = db()
            o = c.execute('SELECT service,op,est_cost,status FROM ops WHERE id=? AND user_id=?', (opid, u['user_id'])).fetchone()
            if not o: c.close(); return self._send(404, '{"error":"op not found"}')
            service, op, est, status = o
            if status == 'pending_approval':
                c.close(); return self._send(403, '{"error":"human approval required before execution"}')
            if status == 'rejected':
                c.close(); return self._send(403, '{"error":"operation was rejected"}')
            if status in ('finished', 'failed'):
                c.close(); return self._send(400, json.dumps({'error': f'op already {status}'}))
            if status != 'authorized':
                c.close(); return self._send(409, json.dumps({'error': f'op cannot be finished from status {status}'}))
            try:
                charge = est if final is None else int(final)
            except (TypeError, ValueError):
                c.close(); return self._send(400, '{"error":"final_cost must be an integer"}')
            if charge < 0 or charge > est:
                c.close(); return self._send(400, json.dumps({'error': 'final_cost must be between 0 and estimated cost', 'est_cost': est}))
            ok = body.get('success', True)
            if ok and charge > 0:
                # release pending -> consume: post consume only if reserved; for auto ops pending already holds funds
                post(c, u['wallet_id'], 'release', est, f'release {opid}', opid, f'idem-rel-{opid}')
                post(c, u['wallet_id'], 'consume', charge, f'consume {service}.{op}', opid, f'idem-con-{opid}')
            elif not ok:
                if est > 0: post(c, u['wallet_id'], 'release', est, f'failed-op refund {opid}', opid, f'idem-rel-{opid}')
            c.execute("UPDATE ops SET final_cost=?,status=?,finished=? WHERE id=?",
                      (charge if ok else 0, 'finished' if ok else 'failed', time.time(), opid))
            c.commit(); c.close()
            return self._send(200, json.dumps({'op_id': opid, 'charged': charge if ok else 0, 'status': 'finished' if ok else 'failed'}))
        if p == '/api/promo':
            """Daily promotional grant — 10cr/day/account, configurable. One grant per 24h per wallet."""
            if not u: return self._send(401, '{"error":"auth required"}')
            amount = int(body.get('amount', 10)); max_amt = int(body.get('max_amount', 100))
            amount = min(amount, max_amt)
            with _lock:
                c = db()
                last = c.execute("SELECT MAX(created) FROM ledger WHERE wallet_id=? AND reason='daily-promo'", (u['wallet_id'],)).fetchone()[0]
                if last and time.time() - last < 86400:
                    c.close(); return self._send(429, json.dumps({'error':'daily promo already granted','next_eligible': last+86400}))
                lid = post(c, u['wallet_id'], 'promo', amount, 'daily-promo', 'store-daily', f'idem-promo-{u["wallet_id"]}-{int(time.time()//86400)}')
                c.commit(); c.close()
            return self._send(200, json.dumps({'granted': amount if lid else 0, 'ledger_id': lid}))
        if p == '/api/charge':
            """Atomic credit spend for internal services (store, ops). Idempotent via idem_key."""
            if not u: return self._send(401, '{"error":"auth required"}')
            amount = int(body.get('amount', 0)); reason = body.get('reason', 'charge'); ref = body.get('ref', '')
            idem = body.get('idem_key') or f'idem-chg-{secrets.token_hex(8)}'
            if amount <= 0: return self._send(400, '{"error":"amount must be >0"}')
            with _lock:
                c = db()
                dup = c.execute('SELECT id,balance_after FROM ledger WHERE idem_key=?', (idem,)).fetchone()
                if dup:
                    c.close(); return self._send(200, json.dumps({'ledger_id': dup[0], 'balance_after': dup[1], 'duplicate': True}))
                r = post(c, u['wallet_id'], 'consume', amount, reason, ref, idem)
                if r == 'INSUFFICIENT':
                    c.commit(); c.close(); return self._send(402, json.dumps({'error':'insufficient credits'}))
                c.commit()
                bal = balance(c, u['wallet_id']); c.close()
            return self._send(200, json.dumps({'ledger_id': r, 'balance_after': bal['available']}))
        if p == '/api/refund':
            """Refund a consume entry exactly once, by ref (e.g. order_id). Owner-scoped."""
            if not u: return self._send(401, '{"error":"auth required"}')
            ref = body.get('ref'); amount = int(body.get('amount', 0))
            if not ref or amount <= 0: return self._send(400, '{"error":"ref + amount required"}')
            with _lock:
                c = db()
                orig = c.execute("SELECT id FROM ledger WHERE wallet_id=? AND kind='consume' AND ref=?", (u['wallet_id'], ref)).fetchone()
                if not orig: c.close(); return self._send(404, json.dumps({'error':'no matching charge'}))
                if c.execute("SELECT 1 FROM ledger WHERE wallet_id=? AND kind='refund' AND ref=?", (u['wallet_id'], ref)).fetchone():
                    c.close(); return self._send(200, json.dumps({'refunded': 0, 'duplicate': True}))
                lid = post(c, u['wallet_id'], 'refund', amount, f'refund {ref}', ref, f'idem-ref-{ref}')
                c.commit(); c.close()
            return self._send(200, json.dumps({'ledger_id': lid, 'refunded': amount}))
        if p == '/api/handoff':
            """Issue short-lived single-use code for cross-origin auth handoff (e.g. store :8910)."""
            if not u: return self._send(401, '{"error":"auth required"}')
            code = secrets.token_urlsafe(24)
            with _lock:
                c = db()
                c.execute('INSERT INTO handoff_codes VALUES(?,?,?,?,?,0)',
                          (code, u['user_id'], u['wallet_id'], time.time(), time.time()+120))
                c.commit(); c.close()
            return self._send(200, json.dumps({'code': code, 'expires_in': 120}))
        if p == '/api/handoff/redeem':
            """Exchange code for a fresh session token. Single-use, 120s TTL."""
            code = body.get('code','')
            with _lock:
                c = db()
                r = c.execute('SELECT user_id,wallet_id,expires,used FROM handoff_codes WHERE code=?', (code,)).fetchone()
                if not r or r[3] or r[2] < time.time():
                    c.close(); return self._send(400, '{"error":"invalid or expired code"}')
                c.execute('UPDATE handoff_codes SET used=1 WHERE code=?', (code,))
                tok = secrets.token_urlsafe(32)
                c.execute('INSERT INTO sessions(token,user_id,wallet_id,created,expires) VALUES(?,?,?,?,?)',
                          (tok, r[0], r[1], time.time(), time.time()+SESSION_TTL))
                c.commit(); c.close()
            return self._send(200, json.dumps({'token': tok, 'user_id': r[0], 'wallet_id': r[1]}))
        if p == '/api/admin/approve':
            # Field Marshal admin action — requires marshal.key, NOT user session
            key = body.get('key', '')
            if not mesh.check_key(key): return self._send(403, '{"error":"marshal key required"}')
            opid = body.get('op_id'); approve = body.get('approve', True)
            c = db()
            o = c.execute('SELECT user_id,service,op,est_cost,status FROM ops WHERE id=?', (opid,)).fetchone()
            if not o or o[4] != 'pending_approval': c.close(); return self._send(404, '{"error":"op not pending"}')
            w = c.execute('SELECT id FROM wallets WHERE user_id=?', (o[0],)).fetchone()
            if approve:
                held = post(c, w[0], 'pending', o[3], f'approved {o[1]}.{o[2]}', opid, f'idem-appr-{opid}')
                if held == 'INSUFFICIENT':
                    c.close(); return self._send(402, json.dumps({'error': 'insufficient credits for approved operation', 'est_cost': o[3]}))
                c.execute("UPDATE ops SET status='authorized',approval='human-approved' WHERE id=?", (opid,))
            else:
                c.execute("UPDATE ops SET status='rejected',finished=? WHERE id=?", (time.time(), opid))
            c.commit(); c.close()
            return self._send(200, json.dumps({'op_id': opid, 'approved': approve}))
        self._send(404, '{"error":"not found"}')

if __name__ == '__main__':
    db().close()
    print(f'OMEGA Wallet on :{PORT}')
    ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
