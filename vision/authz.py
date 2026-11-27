#!/usr/bin/env python3
"""AUTHZ — human authorization & operation gateway (Phase: AUTH GW).

Agents request privileged operations; humans approve/reject/cancel via the
dashboard panel; approved operations execute EXACTLY ONCE, within expiry,
bound to the approved parameter hash. Approvals are single-use.

Security model:
- Agent authentication = existing marshal.key check (mesh.check_key) — NOT replaced.
- Human decision = same channel (dashboard holds the key locally); the security
  property enforced here is binding+expiry+single-use, not a second credential.
  DOCUMENTED LIMITATION: marshal.key is the only credential in the fleet.
- Approval binds: request_id + params_sha256 + operation + expiry.
- Execute validates ALL of: approval status, expiry, params hash, single-use.

Persistence: auth_requests table in vision.db — survives restart.
"""
import os, sys, json, time, hashlib, secrets, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'vision.db')
LOCK = threading.Lock()
DEFAULT_TTL = 900          # 15 min request validity
EXEC_TTL = 300             # approved op must execute within 5 min of decision
ALLOWED_OPS = ('generate', 'github_sync')

def _rid(): return 'auth-'+secrets.token_hex(8)
def params_hash(params):
    return hashlib.sha256(json.dumps(params or {}, sort_keys=True,
                      separators=(',',':')).encode()).hexdigest()

def db():
    import sqlite3
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS auth_requests(
        id TEXT PRIMARY KEY, agent TEXT, operation TEXT, permission TEXT,
        provider TEXT, est_cost REAL, currency TEXT, resources TEXT,
        params TEXT, params_hash TEXT, status TEXT, expires_ts REAL,
        decided_ts REAL, approver TEXT, exec_deadline REAL, result TEXT,
        created_ts REAL)''')
    return c

def _expire_pending():
    with db() as c:
        c.execute("UPDATE auth_requests SET status='expired' WHERE status='pending' AND expires_ts<?",
                  (time.time(),))

def create_request(agent, operation, permission='', provider='', est_cost=None,
                   currency='', resources=None, params=None, ttl=DEFAULT_TTL):
    """agent submits an operation request. Returns request record."""
    if operation not in ALLOWED_OPS:
        return {'error': f'operation must be one of {ALLOWED_OPS}'}
    rid = _rid(); now = time.time()
    rec = {'id': rid, 'agent': str(agent)[:80], 'operation': operation,
           'permission': str(permission)[:200], 'provider': str(provider)[:80],
           'est_cost': est_cost, 'currency': str(currency)[:8],
           'resources': resources or {}, 'params': params or {},
           'params_hash': params_hash(params), 'status': 'pending',
           'expires_ts': now + float(ttl), 'created_ts': now}
    with db() as c:
        c.execute('''INSERT INTO auth_requests VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                  (rid, rec['agent'], operation, rec['permission'], rec['provider'],
                   est_cost, rec['currency'], json.dumps(resources or {}),
                   json.dumps(params or {}), rec['params_hash'], 'pending',
                   rec['expires_ts'], None, None, None, None, now))
    return {'request_id': rid, 'status': 'pending', 'expires_ts': rec['expires_ts'],
            'note': 'awaiting human decision — poll /api/auth/status/<id>'}

def list_pending():
    _expire_pending()
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM auth_requests WHERE status IN('pending','approved') ORDER BY created_ts")]
    for r in rows:
        r['params'] = json.loads(r['params'] or '{}')
        r['resources'] = json.loads(r['resources'] or '{}')
        r['result'] = json.loads(r['result']) if r['result'] else None
        r['cost_display'] = (f"{r['est_cost']} {r['currency']}" if r['est_cost'] is not None else 'unknown')
    return rows

def get_status(rid):
    _expire_pending()
    with db() as c:
        r = c.execute('SELECT * FROM auth_requests WHERE id=?', (rid,)).fetchone()
    if not r: return None
    d = dict(r)
    for k in ('params','resources','result'):
        d[k] = json.loads(d[k]) if d[k] else None
    return d

def decide(rid, decision, approver='human'):
    """human panel action: authorize | reject | cancel.
    authorize -> status 'approved' + exec_deadline = now + EXEC_TTL."""
    _expire_pending()
    now = time.time()
    with LOCK, db() as c:
        r = c.execute('SELECT * FROM auth_requests WHERE id=?', (rid,)).fetchone()
        if not r: return {'error': 'no such request'}
        if r['status'] == 'expired': return {'error': 'request expired'}
        if r['status'] != 'pending':
            return {'error': f"already {r['status']} — decisions are final"}
        if decision == 'authorize':
            c.execute("UPDATE auth_requests SET status='approved', decided_ts=?, approver=?, exec_deadline=? WHERE id=?",
                      (now, str(approver)[:80], now + EXEC_TTL, rid))
            return {'request_id': rid, 'status': 'approved',
                    'exec_deadline': now + EXEC_TTL,
                    'note': 'single-use — agent must execute within deadline with identical params'}
        if decision in ('reject', 'cancel'):
            c.execute("UPDATE auth_requests SET status=?, decided_ts=?, approver=? WHERE id=?",
                      (decision, now, str(approver)[:80], rid))
            return {'request_id': rid, 'status': decision}
        return {'error': 'decision must be authorize|reject|cancel'}

def _dispatch(operation, params):
    """execute the approved operation. Only whitelisted ops."""
    if operation == 'generate':
        prompt = str(params.get('prompt', '')).strip()
        if not prompt: return {'error': 'empty prompt'}
        gens = core.generate(prompt, negative=params.get('negative',''),
            w=int(params.get('width',512)), h=int(params.get('height',512)),
            seed=params.get('seed'), backend=params.get('backend'),
            variations=int(params.get('variations',1)))
        return {'ok': True, 'generations': [
            {'id': g['id'], 'backend': g['backend'], 'seed': g['seed'],
             'path': g['path'], 'sha256': _sha(g['path']) if g.get('path') else None,
             'requested_backend': g.get('requested_backend')} for g in gens]}
    if operation == 'github_sync':
        import ghsync
        return ghsync.sync_evidence(params)
    return {'error': f'unknown operation {operation}'}

def _sha(p):
    import hashlib
    h = hashlib.sha256()
    try:
        with open(p,'rb') as f:
            for ch in iter(lambda:f.read(1<<20),b''): h.update(ch)
        return h.hexdigest()
    except Exception: return None

def execute(rid, params, agent_key_ok=True):
    """secure execution: validate approval, expiry, params binding, single-use."""
    _expire_pending()
    now = time.time()
    with LOCK, db() as c:
        r = c.execute('SELECT * FROM auth_requests WHERE id=?', (rid,)).fetchone()
        if not r: return {'error': 'no such request', 'status': 404}
        if r['status'] == 'expired': return {'error': 'request expired', 'status': 410}
        if r['status'] != 'approved':
            return {'error': f"not approved (status={r['status']}) — single-use approvals cannot be reused", 'status': 409}
        if r['exec_deadline'] and now > r['exec_deadline']:
            c.execute("UPDATE auth_requests SET status='expired' WHERE id=?", (rid,))
            return {'error': 'approval window expired — request a new one', 'status': 410}
        # bind to exact approved params
        if params_hash(params) != r['params_hash']:
            return {'error': 'parameters differ from approved request — approval is bound to exact params', 'status': 409}
        # consume BEFORE executing (single-use even if execution fails)
        c.execute("UPDATE auth_requests SET status='used' WHERE id=?", (rid,))
    # execute outside lock
    try:
        result = _dispatch(r['operation'], params)
    except Exception as e:
        result = {'ok': False, 'error': str(e)[:300]}
    with db() as c:
        c.execute('UPDATE auth_requests SET result=? WHERE id=?',
                  (json.dumps(result, default=str)[:8000], rid))
    return {'request_id': rid, 'status': 'executed', 'result': result}
