#!/usr/bin/env python3
"""INNER FIRE — experience server. Port 8912 (localhost-only by default).
Serves the sensory dashboard and logs session/feedback events.
All data is subjective user report — NOT physiological measurement."""
import os, sys, json, time, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get('INNER_FIRE_PORT', '8912'))
FEEDBACK_LOG = os.path.join(HERE, 'feedback.jsonl')
SESSION_LOG = os.path.join(HERE, 'sessions.jsonl')
_lock = threading.Lock()

def _append(path, rec):
    rec = dict(rec); rec['ts'] = time.time()
    with _lock:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')

def _read_all(path):
    if not os.path.exists(path): return []
    out = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                try: out.append(json.loads(line))
                except Exception: pass
    return out

INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read() \
    if os.path.exists(os.path.join(HERE, 'index.html')) else '<h1>INNER FIRE</h1>'

SAFETY = {
    'max_volume': 0.5, 'max_brightness': 0.85, 'max_vibration': 1.0,
    'session_timeout_s': 1200, 'cooldown_s': 60,
    'no_strobe_above_hz': 3.0, 'no_uv_no_xray': True,
    'note': 'software-only prototype; vibration+heartbeat are SIMULATED; '
            'subjective ratings are not medical measurements',
}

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
        p = urlparse(self.path).path
        if p in ('/', '/index.html'):
            return self._send(200, INDEX, 'text/html; charset=utf-8')
        if p == '/health':
            return self._send(200, json.dumps({'ok': True, 'service': 'inner_fire',
                'version': '0.1.0-prototype'}))
        if p == '/api/safety':
            return self._send(200, json.dumps(SAFETY))
        if p == '/api/feedbacks':
            return self._send(200, json.dumps({'feedback': _read_all(FEEDBACK_LOG)}, default=str))
        if p == '/api/sessions':
            return self._send(200, json.dumps({'sessions': _read_all(SESSION_LOG)}, default=str))
        return self._send(404, '{"error":"not found"}')

    def do_POST(self):
        p = urlparse(self.path).path
        b = self._body()
        if p == '/api/feedback':
            # subjective report — validate shape, clamp values, log verbatim
            fb = {'session': str(b.get('session', ''))[:64],
                  'mode': str(b.get('mode', ''))[:32],
                  'duration_s': float(b.get('duration_s', 0) or 0),
                  'ratings': {}, 'pleasant': b.get('pleasant'),
                  'note': str(b.get('note', ''))[:500],
                  'disclaimer': 'subjective self-report; not a physiological or medical measurement'}
            for k in ('relaxation','motivation','excitement','comfort','energy'):
                try: v = float(b.get('ratings', {}).get(k, b.get(k, 0)))
                except Exception: v = 0.0
                fb['ratings'][k] = max(0.0, min(10.0, v))
            if fb['pleasant'] not in (True, False, None): fb['pleasant'] = None
            _append(FEEDBACK_LOG, fb)
            return self._send(200, json.dumps({'ok': True, 'logged': True}))
        if p == '/api/session':
            ev = b.get('event', 'unknown')
            if ev not in ('start','end','estop','timeout','cooldown'):
                return self._send(400, '{"error":"bad event"}')
            rec = {'session': str(b.get('session',''))[:64], 'event': ev,
                   'mode': str(b.get('mode',''))[:32],
                   'duration_s': float(b.get('duration_s',0) or 0)}
            _append(SESSION_LOG, rec)
            return self._send(200, json.dumps({'ok': True}))
        return self._send(404, '{"error":"not found"}')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'INNER FIRE on :{PORT} (localhost-only)')
    srv.serve_forever()
