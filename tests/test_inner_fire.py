#!/usr/bin/env python3
"""INNER FIRE tests — server endpoints, feedback validation, safety config."""
import os, sys, json, time, subprocess, urllib.request, urllib.error, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
IF = os.path.join(HERE, '..', 'inner_fire')
PORT = 18912
results = []
def rec(name, ok, detail=''):
    results.append({'name': name, 'pass': bool(ok), 'detail': str(detail)[:200]})
    print(('PASS' if ok else 'FAIL'), name, '-', detail)

def req(path, method='GET', body=None, port=PORT):
    url = f'http://127.0.0.1:{port}{path}'
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method,
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')
    except Exception as e:
        return 0, {'error': repr(e)}

def main():
    # isolated data dir: point server at temp logs via env? server uses module paths —
    # instead run in-place but on test port; feedback.jsonl gets test rows (acceptable,
    # they're real logged feedbacks). Use unique session ids.
    env = dict(os.environ, INNER_FIRE_PORT=str(PORT))
    proc = subprocess.Popen([sys.executable, os.path.join(IF, 'server.py')],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            s, _ = req('/health')
            if s == 200: break
            time.sleep(0.3)
        # T1 health + index
        s, h = req('/health'); rec('t1_health', s == 200 and h.get('ok'), h)
        s, _ = req('/')
        # index is HTML not JSON — raw fetch
        raw = urllib.request.urlopen(f'http://127.0.0.1:{PORT}/', timeout=5).read().decode()
        rec('t2_index_served', 'INNER FIRE' in raw and 'estop' in raw.lower(), f'{len(raw)} bytes')
        # T3 safety config present and sane
        s, sf = req('/api/safety')
        rec('t3_safety_config', s == 200 and sf.get('max_volume', 9) <= 0.6
            and sf.get('no_uv_no_xray') is True and sf.get('session_timeout_s', 0) > 0, sf)
        # T4 feedback logging + clamping
        sid = 'test-' + str(int(time.time()))
        s, r = req('/api/feedback', 'POST', {
            'session': sid, 'mode': 'calm', 'duration_s': 42.5,
            'ratings': {'relaxation': 10, 'motivation': -5, 'excitement': 7,
                        'comfort': 99, 'energy': 3},
            'pleasant': True, 'note': 'automated test'})
        rec('t4_feedback_accepted', s == 200 and r.get('ok'), r)
        s, fs = req('/api/feedbacks')
        mine = [f for f in fs.get('feedback', []) if f.get('session') == sid]
        ok = (mine and mine[0]['ratings']['motivation'] == 0.0
              and mine[0]['ratings']['comfort'] == 10.0
              and 'not a physiological' in mine[0].get('disclaimer', ''))
        rec('t5_feedback_clamped_logged', bool(ok), mine[0]['ratings'] if mine else 'missing')
        # T6 bad feedback still safe
        s, r = req('/api/feedback', 'POST', {'ratings': 'garbage', 'pleasant': 'maybe'})
        rec('t6_bad_feedback_safe', s == 200, r)
        # T7 session events
        s, r = req('/api/session', 'POST', {'session': sid, 'event': 'estop', 'mode': 'nova', 'duration_s': 5})
        rec('t7_session_event', s == 200 and r.get('ok'), r)
        s, r = req('/api/session', 'POST', {'event': 'bogus'})
        rec('t8_bad_event_rejected', s == 400, r)
        s, ss = req('/api/sessions')
        rec('t9_sessions_listed', any(x.get('event') == 'estop' for x in ss.get('sessions', [])),
            f"{len(ss.get('sessions', []))} events")
        # T10 404
        s, _ = req('/api/nope'); rec('t10_404', s == 404, s)
    finally:
        proc.terminate(); proc.wait(timeout=5)
    np_ = sum(r['pass'] for r in results)
    print(f"\n=== {np_}/{len(results)} PASS ===")
    return 0 if np_ == len(results) else 1

if __name__ == '__main__':
    sys.exit(main())
