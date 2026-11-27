#!/usr/bin/env python3
"""OMEGA ORCHESTRATOR — unified task plane for the fleet.
Port 8905. Every cross-service action goes through here:
task IDs, idempotency keys, correlation IDs, versioned events,
experiment tracking, aggregated health. Services stay decoupled —
they never call each other; the orchestrator routes for them.
"""
import os, sys, json, time, sqlite3, threading, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mesh'))
import mesh
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'orchestrator.db')
PORT = 8905
LOCK = threading.Lock()
TIMEOUT = 15

SERVICES = {
    'gateway':   {'port': 8088, 'health': '/healthz'},
    'whiteboard':{'port': 8901, 'health': '/health'},
    'proof':     {'port': 8902, 'health': '/health'},
    'intel':     {'port': 8903, 'health': '/health'},
    'foundry':   {'port': 8904, 'health': '/health'},
    'juice':     {'port': 3000, 'health': '/'},
    'dvwa':      {'port': 4280, 'health': '/'},
    'webgoat':   {'port': 18081, 'health': '/WebGoat'},
    'lean':      {'port': 8906, 'health': '/health'},
    'cinema':    {'port': 8907, 'health': '/health'},
    'vision':    {'port': 8908, 'health': '/health'},
}

ROUTES = {
    'intel.solve':        ('POST', 8903, '/api/solve'),
    'intel.benchmark':    ('POST', 8903, '/api/benchmark'),
    'foundry.ingest':     ('POST', 8904, '/api/ingest'),
    'foundry.ingest_path':('POST', 8904, '/api/ingest/path'),
    'foundry.stats':      ('GET',  8904, '/api/stats'),
    'proof.assess_start': ('POST', 8902, '/api/assess/start'),
    'proof.evidence':     ('POST', 8902, '/api/evidence/submit'),
    'proof.verify':       ('GET',  8902, '/api/verify'),
    'proof.profile':      ('GET',  8902, '/api/profile'),
    'whiteboard.draw':    ('POST', 8901, '/api/draw'),
    'lean.verify':        ('POST', 8906, '/api/verify'),
    'lean.archive':       ('GET',  8906, '/api/archive'),
    'lean.toolchain':     ('GET',  8906, '/api/toolchain'),
    'lean.regression':    ('GET',  8906, '/api/regression'),
    'cinema.produce':     ('POST', 8907, '/api/produce'),
    'cinema.productions': ('GET',  8907, '/api/productions'),
    'vision.generate':    ('POST', 8908, '/api/generate'),
    'vision.images':      ('GET',  8908, '/api/images'),
    'vision.dataset':     ('GET',  8908, '/api/dataset'),
    'vision.construct':   ('POST', 8908, '/api/construct'),
    'vision.objects':     ('GET',  8908, '/api/objects'),
    'vision.eval_spatial':('POST', 8908, '/api/eval_spatial'),
    'vision.vlm':         ('POST', 8908, '/api/vlm'),
}

def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS tasks(
        id TEXT PRIMARY KEY, idem_key TEXT UNIQUE, corr TEXT,
        service TEXT, action TEXT, status TEXT,
        payload TEXT, result TEXT, error TEXT,
        ts REAL, done_ts REAL)''')
    return c

def call(method, port, path, body=None, timeout=TIMEOUT):
    url = f'http://127.0.0.1:{port}{path}'
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
        headers={'Content-Type': 'application/json'})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try: out = json.loads(raw)
            except Exception: out = {'raw': raw[:2000].decode('utf-8', 'replace')}
            return r.status, out, int((time.time()-t0)*1000), None
    except urllib.error.HTTPError as e:
        try: out = json.loads(e.read())
        except Exception: out = {'error': f'HTTP {e.code}'}
        return e.code, out, int((time.time()-t0)*1000), f'HTTP {e.code}'
    except Exception as e:
        return 0, {}, int((time.time()-t0)*1000), str(e)

def health_one(name, svc):
    code, body, ms, err = call('GET', svc['port'], svc['health'], timeout=3)
    ok = code == 200 and (not isinstance(body, dict) or body.get('ok', True))
    return {'service': name, 'port': svc['port'], 'up': ok, 'ms': ms,
            'detail': body if isinstance(body, dict) else {}, 'error': err}

def run_task(task_id, corr, service, action, payload, idem):
    """Execute route or pipeline; update task row; emit events."""
    t0 = time.time()
    mesh.emit('task.start', service, {'action': action}, task_id, corr, idem)
    try:
        if action.startswith('pipeline.'):
            result = run_pipeline(action, payload, task_id, corr)
            status, err = ('done' if result.get('ok') else 'failed'), result.get('error')
        else:
            key = f'{service}.{action}'
            route = ROUTES.get(key)
            if not route:
                status, result, err = 'failed', {}, f'no route {key}'
            else:
                method, port, path = route
                # merge task metadata into payload for downstream traceability
                p = dict(payload or {})
                if method == 'POST':
                    p.setdefault('_corr', corr)
                    code, result, ms, err = call(method, port, path, p)
                else:
                    from urllib.parse import urlencode
                    qs = '?' + urlencode(p) if p else ''
                    code, result, ms, err = call(method, port, path + qs)
                status = 'done' if code == 200 else 'failed'
                if status == 'failed' and not err: err = json.dumps(result)[:300]
        latency = int((time.time()-t0)*1000)
        with LOCK, db() as c:
            c.execute('UPDATE tasks SET status=?, result=?, error=?, done_ts=? WHERE id=?',
                      (status, json.dumps(result, default=str)[:8000], err, time.time(), task_id))
        mesh.emit('task.' + status, service, {'action': action, 'latency_ms': latency},
                  task_id, corr, idem)
        mesh.record_experiment(task_id, service, action, payload,
                               result.get('status', result) if isinstance(result, dict) else result,
                               latency, verified=(status == 'done'))
        return status, result, err
    except Exception as e:
        with LOCK, db() as c:
            c.execute('UPDATE tasks SET status=?, error=?, done_ts=? WHERE id=?',
                      ('failed', str(e), time.time(), task_id))
        mesh.emit('task.failed', service, {'action': action, 'err': str(e)}, task_id, corr, idem)
        return 'failed', {}, str(e)

def run_pipeline(action, payload, task_id, corr):
    """Composite cross-service pipelines. Steps emit their own events."""
    steps = []
    if action == 'pipeline.foundry_intel':
        # text → intel solve → store verified result back into foundry
        text = payload.get('text', '')
        if not text: return {'ok': False, 'error': 'empty text', 'steps': steps}
        code, solved, ms, err = call('POST', 8903, '/api/solve',
                                     {'statement': text, '_corr': corr})
        steps.append({'step': 'intel.solve', 'code': code, 'ms': ms})
        if code != 200:
            return {'ok': False, 'error': err or 'solve failed', 'steps': steps}
        result_txt = json.dumps({'problem': solved.get('problem'),
                                 'status': solved.get('status'),
                                 'results': solved.get('results')})[:1500]
        code2, rec, ms2, err2 = call('POST', 8904, '/api/ingest',
            {'content': 'INTEL RESULT ' + result_txt,
             'name': f'intel-{solved.get("problem","x")}.txt',
             'source': 'orchestrator', 'dataset': 'intel-results'})
        steps.append({'step': 'foundry.ingest', 'code': code2, 'ms': ms2,
                      'record': rec.get('id') if isinstance(rec, dict) else None})
        return {'ok': code2 == 200, 'solve': solved, 'foundry_record': rec,
                'steps': steps}
    if action == 'pipeline.proof_gate':
        # evidence → proof examiner panel → credential trail in event log
        body = {k: payload.get(k) for k in
                ('learner', 'skill', 'kind', 'title', 'body', 'url')}
        code, res, ms, err = call('POST', 8902, '/api/evidence/submit', body)
        steps.append({'step': 'proof.evidence', 'code': code, 'ms': ms})
        mesh.emit('pipeline.step', 'proof', {'status': res.get('status') if isinstance(res, dict) else None,
                  'evidence_id': res.get('evidence_id') if isinstance(res, dict) else None},
                  task_id, corr)
        return {'ok': code == 200, 'proof': res, 'steps': steps}
    if action == 'pipeline.foundry_gap_solve':
        # foundry gap analysis → for math-ish records, run intel solve on each
        code, gaps, ms, err = call('GET', 8904, '/api/gaps')
        steps.append({'step': 'foundry.gaps', 'code': code, 'ms': ms})
        code2, recs, ms2, err2 = call('GET', 8904, '/api/records?limit=10')
        solved = []
        for r in (recs if isinstance(recs, list) else []):
            blob = json.dumps(r)[:1200]
            if any(w in blob.lower() for w in ('compute', 'solve', 'equation', '=')):
                c3, s3, m3, e3 = call('POST', 8903, '/api/solve',
                                      {'statement': blob[:400], '_corr': corr})
                solved.append({'record': r.get('id'), 'solve_code': c3,
                               'status': s3.get('status') if isinstance(s3, dict) else None})
                steps.append({'step': 'intel.solve', 'record': r.get('id'), 'code': c3})
        return {'ok': True, 'gaps': gaps, 'attempted': len(solved), 'solved': solved, 'steps': steps}
    return {'ok': False, 'error': f'unknown pipeline {action}', 'steps': steps}

INDEX = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>OMEGA Orchestrator</title>
<style>body{background:#05070f;color:#e8ecf4;font-family:'Segoe UI',system-ui,sans-serif;padding:32px;max-width:1000px;margin:auto}
h1{font-size:28px;letter-spacing:4px;background:linear-gradient(90deg,#7dd3fc,#a78bfa);-webkit-background-clip:text;background-clip:text;color:transparent}
.card{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.09);border-radius:14px;padding:18px;margin:12px 0}
.up{color:#34d399}.down{color:#f87171}.tag{font-family:monospace;font-size:11px;background:rgba(125,211,252,.12);padding:3px 9px;border-radius:12px;color:#7dd3fc}
input,select,textarea{background:#0b1020;color:#e8ecf4;border:1px solid #2a3550;border-radius:8px;padding:8px;width:100%;font-family:monospace;font-size:12px}
button{background:linear-gradient(90deg,#7dd3fc33,#a78bfa33);border:1px solid #7dd3fc55;color:#e8ecf4;padding:10px 20px;border-radius:10px;cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:12px;font-family:monospace}td,th{padding:6px;border-bottom:1px solid #1e293b;text-align:left}
pre{white-space:pre-wrap;font-size:11px;color:#8b98ad;max-height:200px;overflow:auto}
</style></head><body>
<h1>Ω OMEGA ORCHESTRATOR</h1>
<div class="sub" style="color:#7c8aa5;margin-bottom:16px">Unified task plane · :8905 · mesh v1</div>
<div class="card"><b>Fleet Health</b><div id="h"></div></div>
<div class="card"><b>Submit Task</b><br>
service <input id="svc" value="intel" style="width:150px;display:inline-block">
action <input id="act" value="solve" style="width:150px;display:inline-block">
key <input id="key" type="password" placeholder="marshal.key" style="width:200px;display:inline-block">
<br><br>payload <textarea id="pay" rows="3">{"statement":"Compute: 12 * 12"}</textarea><br><br>
<button onclick="sub()">▶ RUN TASK</button> <span id="msg"></span></div>
<div class="card"><b>Recent Tasks</b><div id="t"></div></div>
<div class="card"><b>Event Stream (mesh v1)</b><pre id="e"></pre></div>
<script>
async function j(u,o){const r=await fetch(u,o?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o)}:{});return r.json()}
async function health(){const d=await j('/api/health');document.getElementById('h').innerHTML=
 d.services.map(s=>`<span class="tag ${s.up?'up':'down'}">${s.service}:${s.port} ${s.up?'UP':'DOWN'} ${s.ms}ms</span>`).join(' ')}
async function tasks(){const d=await j('/api/tasks?limit=15');document.getElementById('t').innerHTML=
 `<table><tr><th>task</th><th>svc.act</th><th>status</th><th>ms</th></tr>`+d.tasks.map(t=>
 `<tr><td>${t.id.slice(0,16)}</td><td>${t.service}.${t.action}</td><td class="${t.status=='done'?'up':'down'}">${t.status}</td><td>${t.ms||''}</td></tr>`).join('')+'</table>'}
async function ev(){const d=await j('/api/events?limit=20');document.getElementById('e').textContent=
 d.events.map(e=>`${new Date(e.ts*1000).toLocaleTimeString()} ${e.type} ${e.service} ${e.task_id||''}`).join('\\n')}
async function sub(){const r=await j('/api/task',{key:document.getElementById('key').value,
 service:document.getElementById('svc').value,action:document.getElementById('act').value,
 payload:JSON.parse(document.getElementById('pay').value||'{}')});
 document.getElementById('msg').textContent=JSON.stringify(r).slice(0,200);tasks();ev()}
health();tasks();ev();setInterval(()=>{health();tasks();ev()},4000)
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get('Content-Length', 0))
        try: return json.loads(self.rfile.read(n) or b'{}')
        except Exception: return {}

    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        q = dict(x.split('=', 1) for x in urlparse(self.path).query.split('&') if '=' in x)
        if p in ('/', '/index.html'):
            return self._send(200, INDEX, 'text/html; charset=utf-8')
        if p == '/health':
            return self._send(200, '{"ok":true,"service":"orchestrator","schema":%d}' % mesh.SCHEMA_V)
        if p == '/api/health':
            results = [health_one(n, s) for n, s in SERVICES.items()]
            return self._send(200, json.dumps({'ts': time.time(), 'services': results,
                                               'up': sum(1 for r in results if r['up']),
                                               'total': len(results)}))
        if p == '/api/tasks':
            with db() as c:
                rows = c.execute('SELECT * FROM tasks ORDER BY ts DESC LIMIT ?',
                                 (int(q.get('limit', 50)),)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try: d['result'] = json.loads(d['result']) if d['result'] else None
                except Exception: pass
                d['ms'] = int((d['done_ts'] or d['ts']) * 1000) - int(d['ts'] * 1000) if d['done_ts'] else None
                out.append(d)
            return self._send(200, json.dumps({'tasks': out}))
        if p.startswith('/api/task/'):
            tid = p[10:]
            with db() as c:
                r = c.execute('SELECT * FROM tasks WHERE id=?', (tid,)).fetchone()
            if not r: return self._send(404, '{"error":"no such task"}')
            d = dict(r)
            try: d['result'] = json.loads(d['result']) if d['result'] else None
            except Exception: pass
            return self._send(200, json.dumps(d))
        if p == '/api/events':
            return self._send(200, json.dumps({'schema': mesh.SCHEMA_V,
                                               'events': mesh.tail_events(int(q.get('limit', 100)))}))
        if p == '/api/experiments':
            return self._send(200, json.dumps({'experiments': mesh.tail_experiments(int(q.get('limit', 100)))}))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if p == '/api/task':
            if not mesh.check_key(b.get('key')):
                mesh.emit('audit', 'orchestrator', {'denied': 'bad-key', 'action': b.get('action')})
                return self._send(403, '{"error":"marshal key required"}')
            service = str(b.get('service', '')).strip()
            action = str(b.get('action', '')).strip()
            payload = b.get('payload') or {}
            idem = b.get('idem_key') or None
            if not service or not action:
                return self._send(400, '{"error":"service and action required"}')
            task_id, corr, idem = mesh.task_ids(idem)
            # idempotency: same idem_key returns existing task
            if idem:
                with db() as c:
                    ex = c.execute('SELECT id FROM tasks WHERE idem_key=?', (idem,)).fetchone()
                if ex:
                    return self._send(200, json.dumps({'task_id': ex['id'], 'deduplicated': True}))
            with LOCK, db() as c:
                c.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                          (task_id, idem, corr, service, action, 'running',
                           json.dumps(payload, default=str)[:8000], None, None, time.time(), None))
            # run async so HTTP returns immediately
            threading.Thread(target=run_task,
                             args=(task_id, corr, service, action, payload, idem),
                             daemon=True).start()
            return self._send(200, json.dumps({'task_id': task_id, 'correlation_id': corr,
                                               'status': 'running'}))
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Orchestrator on :{PORT} — mesh schema v{mesh.SCHEMA_V}')
    srv.serve_forever()
