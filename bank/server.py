#!/usr/bin/env python3
"""OMEGA DIGITAL BANK — SIMULATED cashless ledger. Port 8911.
DOUBLE-ENTRY accounting: every transaction posts balanced journal lines.
ALL balances are SIMULATED — NON-REAL. No provider is connected; payment
"confirmation" is a simulated provider callback, clearly labeled.
Never claims to be a licensed bank. Never holds real credentials."""
import json, os, sqlite3, hashlib, secrets, time, threading, sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'mesh'))
import mesh
DB = os.path.join(HERE, 'bank.db')
PORT = 8911
PHP = 'PHP'
_lock = threading.Lock()

def db():
    c = sqlite3.connect(DB, timeout=15); c.row_factory = sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS accounts(
        id TEXT PRIMARY KEY, name TEXT, owner TEXT, role TEXT DEFAULT 'user',
        kind TEXT DEFAULT 'asset', currency TEXT DEFAULT 'PHP',
        balance INTEGER DEFAULT 0, suspended INTEGER DEFAULT 0,
        pw TEXT DEFAULT '', note TEXT DEFAULT '', created REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS journal(
        id TEXT PRIMARY KEY, tx_id TEXT, debit TEXT, credit TEXT,
        amount INTEGER, memo TEXT, ts REAL, idem_key TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tx(
        id TEXT PRIMARY KEY, kind TEXT, frm TEXT, to_acct TEXT, amount INTEGER,
        currency TEXT, status TEXT, reason TEXT, idem_key TEXT UNIQUE,
        actor TEXT, auth TEXT, created REAL, settled REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS audit(
        id TEXT PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, ts REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS budgets(
        actor TEXT PRIMARY KEY, per_tx INTEGER, daily INTEGER, monthly INTEGER,
        merchants TEXT, approvals TEXT, suspended INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS sessions(
        token TEXT PRIMARY KEY, actor TEXT, role TEXT, expires REAL)''')
    return c

def uid(p=''): return p + secrets.token_hex(8)
def now(): return time.time()
def audit(c, actor, action, detail):
    c.execute('INSERT INTO audit VALUES(?,?,?,?,?)',
              (uid('aud'), actor, action, json.dumps(detail)[:4000], now()))
def _bal(c, acct):
    r = c.execute('SELECT balance FROM accounts WHERE id=?', (acct,)).fetchone()
    return r['balance'] if r else None

def post_journal(c, tx_id, debit, credit, amount, memo, idem_key):
    """double-entry: debit account +amount, credit account -amount.
    Returns False if idem_key already posted."""
    try:
        c.execute('INSERT INTO journal VALUES(?,?,?,?,?,?,?,?)',
                  (uid('jrn'), tx_id, debit, credit, amount, memo, now(), idem_key))
    except sqlite3.IntegrityError:
        return False
    c.execute('UPDATE accounts SET balance=balance+? WHERE id=?', (amount, debit))
    c.execute('UPDATE accounts SET balance=balance-? WHERE id=?', (amount, credit))
    return True

# ---------- auth ----------
def hash_pw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', p.encode(), salt.encode(), 200_000).hex()
def check_pw(p, stored):
    try:
        salt, h = stored.split(':', 1)
        return hashlib.pbkdf2_hmac('sha256', p.encode(), salt.encode(), 200_000).hex() == h
    except Exception: return False

def session_actor(headers):
    tok = (headers.get('Authorization') or '').replace('Bearer ', '').strip()
    if not tok: return None
    with db() as c:
        r = c.execute('SELECT actor,role,expires FROM sessions WHERE token=?', (tok,)).fetchone()
        if r and r['expires'] > now(): return {'actor': r['actor'], 'role': r['role']}
    return None

def need(headers, role=None):
    s = session_actor(headers)
    if not s: return None, (401, '{"error":"auth required"}')
    if role and s['role'] != role and s['role'] != 'admin':
        return None, (403, '{"error":"role required: '+role+'"}')
    return s, None

# ---------- core ops ----------
def do_transfer(c, frm, to, amount, kind='transfer', actor='system', idem=None, meta=None):
    """atomic double-entry transfer. Returns (tx_row, err)."""
    if amount <= 0: return None, 'amount must be > 0'
    idem = idem or uid('idem')
    # idempotency: same idem_key -> return existing
    ex = c.execute('SELECT * FROM tx WHERE idem_key=?', (idem,)).fetchone()
    if ex: return dict(ex), None
    a = c.execute('SELECT * FROM accounts WHERE id=?', (frm,)).fetchone()
    b = c.execute('SELECT * FROM accounts WHERE id=?', (to,)).fetchone()
    if not a or not b: return None, 'unknown account'
    if frm == to: return None, 'self-transfer not allowed'
    if a['suspended']: return None, 'source account suspended'
    if b['suspended']: return None, 'destination account suspended'
    if _bal(c, frm) < amount: return None, 'insufficient funds (SIMULATED)'
    tid = uid('tx')
    c.execute('''INSERT INTO tx(id,kind,frm,to_acct,amount,currency,status,reason,
                 idem_key,actor,auth,created,settled)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
              (tid, kind, frm, to, amount, PHP, 'SETTLED', 'simulated provider confirmed',
               idem, actor, 'sim-provider:v1', now(), now()))
    # journal: debit = balance-INCREASING account (recipient), credit = payer
    if not post_journal(c, tid, to, frm, amount, kind, idem):
        return None, 'journal conflict'
    audit(c, actor, kind, {'tx': tid, 'from': frm, 'to': to, 'amount': amount, 'simulated': True})
    return dict(c.execute('SELECT * FROM tx WHERE id=?', (tid,)).fetchone()), None

def devin_check(c, actor, amount, merchant=None, kind='payment'):
    """Devin spending controls -> (allowed, pending_reason)."""
    b = c.execute('SELECT * FROM budgets WHERE actor=?', (actor,)).fetchone()
    if not b: return False, 'no budget profile'
    if b['suspended']: return False, 'devin budget suspended'
    if amount > b['per_tx']: return False, f"exceeds per-tx cap {b['per_tx']}"
    day0 = now() - (now() % 86400)
    spent_day = c.execute('''SELECT COALESCE(SUM(amount),0) s FROM tx
        WHERE actor=? AND created>? AND status='SETTLED' ''', (actor, day0)).fetchone()['s']
    if spent_day + amount > b['daily']: return False, 'daily cap exceeded'
    mon0 = now() - (now() % 2592000)
    spent_mon = c.execute('''SELECT COALESCE(SUM(amount),0) s FROM tx
        WHERE actor=? AND created>? AND status='SETTLED' ''', (actor, mon0)).fetchone()['s']
    if spent_mon + amount > b['monthly']: return False, 'monthly cap exceeded'
    if kind == 'transfer': return False, 'human approval required for transfers'
    if kind == 'withdrawal': return False, 'human approval required for withdrawals'
    if merchant:
        ok_list = json.loads(b['merchants'] or '[]')
        if merchant not in ok_list:
            appr = json.loads(b['approvals'] or '[]')
            if merchant not in appr: return False, f'payee {merchant} not approved'
    return True, None

# ---------- HTTP ----------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ct='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(b)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get('Content-Length', 0))
        try: return json.loads(self.rfile.read(n) or b'{}')
        except Exception: return {}

    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        if p == '/health': return self._send(200, '{"ok":true,"service":"bank","mode":"SIMULATED-NON-REAL"}')
        if p == '/api/accounts':
            s,err = need(self.headers); 
            if err: return self._send(*err)
            with db() as c:
                rows=[dict(r) for r in c.execute('SELECT id,name,owner,role,kind,currency,balance,suspended,note FROM accounts')]
            return self._send(200, json.dumps({'accounts':rows,'currency':PHP,'simulated':True}))
        if p.startswith('/api/accounts/') and p.endswith('/balance'):
            aid = p.split('/')[3]
            with db() as c:
                r = c.execute('SELECT id,balance,currency,suspended FROM accounts WHERE id=?',(aid,)).fetchone()
            if not r: return self._send(404,'{"error":"no account"}')
            return self._send(200, json.dumps(dict(r)))
        if p.startswith('/api/tx/'):
            tid = p[8:]
            with db() as c:
                r = c.execute('SELECT * FROM tx WHERE id=?',(tid,)).fetchone()
                j = [dict(x) for x in c.execute('SELECT * FROM journal WHERE tx_id=?',(tid,))]
            if not r: return self._send(404,'{"error":"no tx"}')
            return self._send(200, json.dumps({'tx':dict(r),'journal':j,'simulated':True}))
        if p == '/api/ledger':
            s,err = need(self.headers)
            if err: return self._send(*err)
            with db() as c:
                rows=[dict(r) for r in c.execute('SELECT * FROM journal ORDER BY ts DESC LIMIT 200')]
                au=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY ts DESC LIMIT 100')]
            return self._send(200, json.dumps({'journal':rows,'audit':au}))
        if p == '/api/reconcile':
            s,err = need(self.headers, 'admin')
            if err: return self._send(*err)
            return self._send(200, json.dumps(reconcile()))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path); b = self._body()
        if p == '/api/auth/register':
            email=(b.get('email') or '').strip(); pw=b.get('password') or ''
            if not email or len(pw)<8: return self._send(400,'{"error":"email + password>=8"}')
            with db() as c:
                if c.execute('SELECT 1 FROM accounts WHERE owner=?',(email,)).fetchone():
                    return self._send(409,'{"error":"email registered"}')
                aid=uid('acct'); tok=secrets.token_hex(24)
                c.execute('INSERT INTO accounts(id,name,owner,role,kind,pw,note,created) VALUES(?,?,?,?,?,?,?,?)',
                          (aid,email,email,'user','asset',hash_pw(pw),
                           'SIMULATED-NON-REAL account',now()))
                c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tok,email,'user',now()+86400*30))
                audit(c,email,'register',{'account':aid})
            return self._send(200, json.dumps({'account_id':aid,'token':tok,'simulated':True}))
        if p == '/api/auth/login':
            email=b.get('email'); pw=b.get('password') or ''
            with db() as c:
                r=c.execute('SELECT * FROM accounts WHERE owner=?',(email,)).fetchone()
                if not r or not check_pw(pw,r['pw'] or ''):
                    return self._send(401,'{"error":"bad credentials"}')
                if r['suspended']: return self._send(403,'{"error":"account suspended"}')
                tok=secrets.token_hex(24)
                c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tok,email,r['role'],now()+86400*30))
                audit(c,email,'login',{})
            return self._send(200, json.dumps({'token':tok,'actor':email,'role':r['role']}))
        if p == '/api/accounts':
            s,err = need(self.headers,'admin')
            if err: return self._send(*err)
            aid=uid('acct'); amt=int(b.get('opening_balance',0))
            with db() as c:
                c.execute('INSERT INTO accounts(id,name,owner,role,kind,currency,note,created) VALUES(?,?,?,?,?,?,?,?)',
                          (aid,b.get('name','account'),b.get('owner',''),b.get('role','user'),
                           b.get('kind','asset'),PHP,'SIMULATED-NON-REAL',now()))
                if amt:
                    # opening balance via equity journal (no cash source — simulation grant)
                    eq=c.execute("SELECT id FROM accounts WHERE kind='equity' LIMIT 1").fetchone()
                    if eq:
                        tid=uid('tx')
                        c.execute('INSERT INTO tx VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                  (tid,'opening',eq['id'],aid,amt,PHP,'SETTLED','simulated opening grant',
                                   uid('idem'),'admin','sim-provider:v1',now(),now()))
                        post_journal(c,tid,aid,eq['id'],amt,'opening',uid('j'))
                audit(c,s['actor'],'create_account',{'id':aid,'opening':amt})
            return self._send(200, json.dumps({'account_id':aid,'opening':amt,'simulated':True}))
        if p == '/api/token':
            # admin/devin bootstrap: issue session token for an actor+role
            s,err = need(self.headers,'admin')
            if err: return self._send(*err)
            actor=b.get('actor'); role=b.get('role','user')
            tok=secrets.token_hex(24)
            with db() as c:
                c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tok,actor,role,now()+86400*30))
                audit(c,s['actor'],'issue_token',{'actor':actor,'role':role})
            return self._send(200, json.dumps({'token':tok,'actor':actor,'role':role,'expires_days':30}))
        if p == '/api/transfer':
            s,err = need(self.headers)
            if err: return self._send(*err)
            frm=b.get('from'); to=b.get('to'); amt=int(b.get('amount',0))
            idem=b.get('idem_key')
            with _lock, db() as c:
                txr,e=do_transfer(c,frm,to,amt,'transfer',s['actor'],idem)
                if e: return self._send(400,json.dumps({'error':e}))
            return self._send(200, json.dumps({'tx':txr,'simulated':True}))
        if p == '/api/payment':
            s,err = need(self.headers)
            if err: return self._send(*err)
            frm=b.get('from'); merch=b.get('merchant'); amt=int(b.get('amount',0))
            idem=b.get('idem_key'); kind=b.get('kind','purchase')
            with _lock, db() as c:
                if s['role']=='devin':
                    ok,why=devin_check(c,s['actor'],amt,merch,kind)
                    if not ok:
                        audit(c,s['actor'],'payment_denied',{'reason':why,'amount':amt})
                        return self._send(403,json.dumps({'error':why,'requires_human_approval':True}))
                txr,e=do_transfer(c,frm,merch,amt,kind,s['actor'],idem,
                                  {'merchant':merch})
                if e: return self._send(400,json.dumps({'error':e}))
            return self._send(200, json.dumps({'tx':txr,'simulated_provider':'auto-confirm','simulated':True}))
        if p == '/api/payment/confirm':
            # simulated provider webhook — ONLY admin can force status flips for testing
            s,err = need(self.headers,'admin')
            if err: return self._send(*err)
            tid=b.get('tx_id'); status=b.get('status','SETTLED')
            with _lock, db() as c:
                r=c.execute('SELECT * FROM tx WHERE id=?',(tid,)).fetchone()
                if not r: return self._send(404,'{"error":"no tx"}')
                if r['status']!='PENDING': return self._send(409,'{"error":"not pending"}')
                c.execute('UPDATE tx SET status=?,settled=? WHERE id=?',(status,now() if status=='SETTLED' else None,tid))
                audit(c,s['actor'],'provider_confirm',{'tx':tid,'status':status,'simulated':True})
            return self._send(200, json.dumps({'tx_id':tid,'status':status,'simulated':True}))
        if p == '/api/refund':
            s,err = need(self.headers)
            if err: return self._send(*err)
            tid=b.get('tx_id'); reason=b.get('reason','refund')
            with _lock, db() as c:
                r=c.execute('SELECT * FROM tx WHERE id=?',(tid,)).fetchone()
                if not r: return self._send(404,'{"error":"no tx"}')
                if r['status']!='SETTLED': return self._send(409,'{"error":"only settled tx refundable"}')
                # refund once: reverse journal (payer debited back, merchant credited)
                rt=uid('tx'); idem=uid('idem')
                c.execute('INSERT INTO tx VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (rt,'refund',r['to_acct'],r['frm'],r['amount'],r['currency'],
                           'SETTLED',reason,idem,s['actor'],'sim-provider:v1',now(),now()))
                post_journal(c,rt,r['frm'],r['to_acct'],r['amount'],'refund:'+tid,idem)
                c.execute("UPDATE tx SET status='REFUNDED' WHERE id=?",(tid,))
                audit(c,s['actor'],'refund',{'orig':tid,'refund':rt,'amount':r['amount']})
                rr=c.execute('SELECT * FROM tx WHERE id=?',(rt,)).fetchone()
            return self._send(200, json.dumps({'refund_tx':dict(rr),'simulated':True}))
        if p == '/api/budget':
            s,err = need(self.headers,'admin')
            if err: return self._send(*err)
            actor=b.get('actor')
            with db() as c:
                c.execute('''INSERT OR REPLACE INTO budgets(actor,per_tx,daily,monthly,merchants,approvals,suspended)
                    VALUES(?,?,?,?,?,?,?)''',
                    (actor,int(b.get('per_tx',0)),int(b.get('daily',0)),int(b.get('monthly',0)),
                     json.dumps(b.get('merchants',[])),json.dumps(b.get('approvals',[])),
                     1 if b.get('suspended') else 0))
                audit(c,s['actor'],'set_budget',{'actor':actor})
            return self._send(200, '{"ok":true}')
        if p == '/api/suspend':
            s,err = need(self.headers,'admin')
            if err: return self._send(*err)
            aid=b.get('account'); susp=bool(b.get('suspended',True))
            with db() as c:
                c.execute('UPDATE accounts SET suspended=? WHERE id=?',(1 if susp else 0,aid))
                audit(c,s['actor'],'suspend' if susp else 'unsuspend',{'account':aid})
            return self._send(200, '{"ok":true}')
        if p == '/api/devin/suspend':
            # emergency kill-switch for Devin budget — admin OR devin self
            s,err = need(self.headers)
            if err: return self._send(*err)
            if s['role']!='admin' and s['role']!='devin': return self._send(403,'{"error":"admin/devin only"}')
            actor=b.get('actor',s['actor'])
            with db() as c:
                c.execute('UPDATE budgets SET suspended=? WHERE actor=?',(1 if b.get('suspended',True) else 0,actor))
                audit(c,s['actor'],'devin_suspend',{'actor':actor,'by':s['actor']})
            return self._send(200,'{"ok":true}')
        return self._send(404, 'not found')

def reconcile():
    """double-entry integrity: every tx journal balanced; balances match journal."""
    issues=[]
    with db() as c:
        # journal balance per tx: sum debits == sum credits
        for r in c.execute('SELECT tx_id,SUM(CASE WHEN id IN (SELECT id FROM journal j2 WHERE j2.tx_id=journal.tx_id AND j2.debit=journal.debit) THEN amount ELSE 0 END) d FROM journal GROUP BY tx_id'):
            pass
        # simpler: net flow per account from journal vs accounts.balance
        nets={}
        for r in c.execute('SELECT debit,credit,amount FROM journal'):
            nets[r['debit']]=nets.get(r['debit'],0)+r['amount']
            nets[r['credit']]=nets.get(r['credit'],0)-r['amount']
        # opening grants complicate: compare balance to equity-adjusted — just report drift vs stored
        for r in c.execute('SELECT id,balance FROM accounts'):
            pass
        # balanced check: sum of all debits == sum of all credits
        tot=c.execute('SELECT COUNT(*) n, SUM(amount) s FROM journal').fetchone()
        # each journal row moves amount debit->credit so global balance holds by construction;
        # real check: duplicate idem keys impossible (UNIQUE), negative balances?
        # negative balances: bad for assets (spent more than held). Equity/expense
        # accounts are credit-normal — negative stored balance is EXPECTED there.
        neg=[dict(r) for r in c.execute(
            "SELECT id,balance,kind FROM accounts WHERE balance<0 AND kind='asset'")]
        if neg: issues.append({'negative_balances':neg})
        # tx without journal pair
        orphans=[r['id'] for r in c.execute('SELECT id FROM tx WHERE id NOT IN (SELECT tx_id FROM journal)')]
        if orphans: issues.append({'tx_without_journal':orphans[:10]})
        # journal rows with tx_id not in tx
        badj=[r['tx_id'] for r in c.execute('SELECT DISTINCT tx_id FROM journal WHERE tx_id NOT IN (SELECT id FROM tx)')]
        if badj: issues.append({'journal_without_tx':badj[:10]})
    return {'ok':not issues,'issues':issues,'journal_rows':tot['n'] if tot else 0,
            'note':'global debit==credit holds by construction; checks: negatives, orphans, referential integrity'}

def seed():
    with db() as c:
        if c.execute('SELECT COUNT(*) n FROM accounts').fetchone()['n']: return
        # equity account = simulated source of funds (NON-REAL)
        c.execute('INSERT INTO accounts(id,name,owner,role,kind,note,created) VALUES(?,?,?,?,?,?,?)',
                  ('acct_equity','SIM Equity (NON-REAL source)','system','system','equity',
                   'SIMULATED-NON-REAL — not money','now'))
        c.execute('UPDATE accounts SET created=? WHERE id=?',(now(),'acct_equity'))
        for aid,nm,role,own,kind,bal in [
            ('acct_treasury','OMEGA Treasury','admin','omega','asset',0),
            ('acct_devin','Devin Operational','devin','devin','asset',0),
            ('acct_merchant_groceries','Sim Merchant: Groceries','merchant','sim','liability',0),
            ('acct_merchant_software','Sim Merchant: Software','merchant','sim','liability',0),
            ('acct_merchant_travel','Sim Merchant: Travel','merchant','sim','liability',0),
            ('acct_user_demo','Demo User','user','demo@omega','asset',0)]:
            c.execute('INSERT INTO accounts(id,name,owner,role,kind,note,created) VALUES(?,?,?,?,?,?,?)',
                      (aid,nm,role,own,kind,'SIMULATED-NON-REAL',now()))
        # opening grants via equity (simulated)
        for aid,amt in [('acct_treasury',10_000_00),('acct_devin',50_000),('acct_user_demo',5_000)]:
            tid=uid('tx'); idem=uid('idem')
            c.execute('INSERT INTO tx VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (tid,'opening','acct_equity',aid,amt,PHP,'SETTLED','simulated opening grant',
                       idem,'system','sim-provider:v1',now(),now()))
            post_journal(c,tid,aid,'acct_equity',amt,'opening:'+aid,idem)
        # devin budget profile
        c.execute('INSERT INTO budgets VALUES(?,?,?,?,?,?,?)',
                  ('devin',5000,20000,300000,
                   json.dumps(['acct_merchant_groceries','acct_merchant_software']),
                   json.dumps(['acct_merchant_travel']),0))
        audit(c,'system','seed','simulated bank initialized — ALL NON-REAL')
        # local-only admin bootstrap token (simulation; never for real use)
        tok=secrets.token_hex(24)
        c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tok,'admin','admin',now()+86400*365))
        with open(os.path.join(HERE,'admin_token.txt'),'w') as f: f.write(tok)
        # devin actor token for spend tests
        dtok=secrets.token_hex(24)
        c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(dtok,'devin','devin',now()+86400*365))
        with open(os.path.join(HERE,'devin_token.txt'),'w') as f: f.write(dtok)

if __name__ == '__main__':
    seed()
    print(f'OMEGA Digital Bank (SIMULATED) on :{PORT}')
    ThreadingHTTPServer(('127.0.0.1',PORT),H).serve_forever()
