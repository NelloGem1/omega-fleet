#!/usr/bin/env python3
"""OMEGA FLEET — integration test suite.
Live-tests every service contract + orchestrator pipelines.
Run: python tests/test_fleet.py   (services must be running)
Exit 0 = all pass. Prints PASS/FAIL per check.
"""
import json, os, sys, time, urllib.request, urllib.error

FLEET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = open(os.path.join(FLEET, 'marshal.key')).read().strip()
BASE = 'http://127.0.0.1'
RESULTS = []

def call(method, port, path, body=None, timeout=8):
    url = f'{BASE}:{port}{path}'
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try: return r.status, json.loads(raw)
            except Exception: return r.status, {'raw': raw[:200].decode('utf-8','replace')}
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read())
        except Exception: return e.code, {}
    except Exception as e:
        return 0, {'error': str(e)}

def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")

def wait_task(tid, port=8905, tries=30):
    for _ in range(tries):
        c, t = call('GET', port, f'/api/task/{tid}')
        if c == 200 and t.get('status') in ('done', 'failed'):
            return t
        time.sleep(0.4)
    return {'status': 'timeout'}

def main():
    print('=== OMEGA FLEET INTEGRATION TESTS ===\n')

    # 1. Health contracts — every service must answer /health or /
    for name, port, path in [
        ('gateway',8088,'/healthz'), ('whiteboard',8901,'/health'),
        ('proof',8902,'/health'), ('intel',8903,'/health'),
        ('foundry',8904,'/health'), ('orchestrator',8905,'/health'),
        ('juice',3000,'/'), ('dvwa',4280,'/')]:
        c, b = call('GET', port, path)
        ok = c == 200
        check(f'health:{name}:{port}', ok, f'HTTP {c}')

    # 2. Gateway contracts
    c, b = call('GET', 8088, '/status.json')
    check('gateway.status.json', c == 200 and 'proof' in b, f'{len(b)} apps tracked')
    c, b = call('GET', 8088, '/sentry.json')
    check('gateway.sentry.json', c == 200 and 'stats' in b)
    c, b = call('GET', 8088, '/agents.json')
    check('gateway.agents.json', c == 200 and len(b.get('agents',[])) >= 7,
          f"{len(b.get('agents',[]))} agents")
    # file app serving
    c, _ = call('GET', 8088, '/file/os_encyclopedia')
    check('gateway.file-app', c == 200, 'encyclopedia served')
    # marshal auth on destructive route
    c, _ = call('POST', 8088, '/update', {})
    check('gateway.auth:unauth-update-blocked', c == 403, f'HTTP {c}')

    # 3. Proof engine contracts
    c, b = call('GET', 8902, '/api/taxonomy')
    check('proof.taxonomy', c == 200 and len(b.get('domains',{})) == 10,
          f"{len(b.get('domains',{}))} domains")
    c, b = call('GET', 8902, '/api/verify', None)
    # verify needs token param — call with query
    c, b = call('GET', 8902, '/api/verify?token=invalid')
    check('proof.verify:bad-token-rejected', c == 200 and b.get('valid') is False,
          str(b)[:80])
    c, b = call('GET', 8902, '/api/profile?id=test_agent')
    check('proof.profile', c == 200 and 'skills' in b)

    # 4. Intel contracts
    c, b = call('GET', 8903, '/api/metrics')
    check('intel.metrics', c == 200 and 'runs' in b, f"runs={b.get('runs')}")
    c, b = call('POST', 8903, '/api/solve', {'statement': 'Compute: 7 * 8'})
    check('intel.solve', c == 200 and b.get('status') in ('verified','partial','done'),
          f"status={b.get('status')}")
    # unverifiable objective must be rejected (intake contract)
    c, b = call('POST', 8903, '/api/solve', {'statement': 'Solve world hunger'})
    check('intel.intake:rejects-unverifiable', c == 422, f'HTTP {c}')

    # 5. Foundry contracts
    c, b = call('GET', 8904, '/api/stats')
    check('foundry.stats', c == 200 and 'records' in b, f"{b.get('records')} records")
    c, b = call('GET', 8904, '/api/gaps')
    check('foundry.gaps', c == 200 and 'gaps' in b, f"{len(b.get('gaps',[]))} gaps")
    c, b = call('GET', 8904, '/api/export/csv')
    check('foundry.export-csv', c == 200 and 'modality' in str(b)[:500])

    # 6. Orchestrator contracts
    c, b = call('GET', 8905, '/api/health')
    check('orch.health-aggregate', c == 200 and b.get('up',0) >= 6,
          f"{b.get('up')}/{b.get('total')} up")
    # auth required
    c, b = call('POST', 8905, '/api/task', {'service':'intel','action':'solve','payload':{}})
    check('orch.auth:bad-key-403', c == 403, f'HTTP {c}')
    # real task: intel.solve via orchestrator (unique idem key per run)
    idem = f'test-mul-81-{int(time.time())}'
    c, b = call('POST', 8905, '/api/task', {
        'key': KEY, 'service': 'intel', 'action': 'solve',
        'payload': {'statement': 'Compute: 9 * 9'}, 'idem_key': idem})
    check('orch.task:submit', c == 200 and b.get('task_id'), b.get('task_id',''))
    tid = b.get('task_id')
    t = wait_task(tid) if tid else {'status':'none'}
    check('orch.task:done', t.get('status') == 'done',
          f"{t.get('status')} err={t.get('error')}")
    # idempotency — same key must dedupe
    c, b2 = call('POST', 8905, '/api/task', {
        'key': KEY, 'service': 'intel', 'action': 'solve',
        'payload': {'statement': 'Compute: 9 * 9'}, 'idem_key': idem})
    check('orch.idempotency:dedupe', b2.get('deduplicated') is True and b2.get('task_id') == tid)
    # events emitted
    c, b = call('GET', 8905, '/api/events?limit=20')
    evs = b.get('events', [])
    check('mesh.events:task-lifecycle', any(e.get('task_id') == tid for e in evs),
          f'{len(evs)} events')
    # experiments recorded
    c, b = call('GET', 8905, '/api/experiments?limit=20')
    check('mesh.experiments', any(x.get('task_id') == tid for x in b.get('experiments',[])))

    # 7. Pipeline: foundry_intel (Foundry↔Intel integration)
    c, b = call('POST', 8905, '/api/task', {
        'key': KEY, 'service': 'intel', 'action': 'pipeline.foundry_intel',
        'payload': {'text': 'Compute: 15 + 27'}})
    check('pipeline.foundry_intel:submit', c == 200 and b.get('task_id'))
    t = wait_task(b.get('task_id'))
    ok = t.get('status') == 'done' and isinstance(t.get('result'), dict) and t['result'].get('ok')
    check('pipeline.foundry_intel:done', ok, f"status={t.get('status')}")

    # 8. Whiteboard auth boundary
    c, b = call('POST', 8901, '/api/draw', {'shape': 'text', 'args': ['x']})
    check('whiteboard.auth:unauth-draw-403', c == 403, f'HTTP {c}')
    c, b = call('POST', 8901, '/api/draw', {'key': KEY, 'shape': 'text', 'args': ['mesh-test ✓']})
    check('whiteboard.draw:authed', c == 200 and b.get('ok'))

    # 9. Watchdog liveness (process exists → services will revive)
    check('watchdog.file', os.path.exists(os.path.join(FLEET, 'watchdog.py')))

    # summary
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f'\n=== {npass}/{len(RESULTS)} PASS ===')
    return 0 if npass == len(RESULTS) else 1

if __name__ == '__main__':
    sys.exit(main())
