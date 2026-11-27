#!/usr/bin/env python3
"""OMEGA LEAN ENGINE — HTTP server. Port 8906.
Claim intake → formalize → agents → REAL Lean 4 kernel → archive."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mesh'))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import core, mesh

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8906
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read() \
    if os.path.exists(os.path.join(HERE, 'index.html')) else '<h1>OMEGA Lean</h1>'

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
            return self._send(200, '{"ok":true,"service":"lean","lean":%s}' % json.dumps(core.toolchain().get('lean')))
        if p == '/api/toolchain':
            return self._send(200, json.dumps(core.toolchain(force=True)))
        if p == '/api/archive':
            return self._send(200, json.dumps({'verifications': core.archive(
                int(q.get('limit',50)), q.get('status'))}))
        if p == '/api/lessons':
            return self._send(200, json.dumps({'lessons': core.lessons(int(q.get('limit',50)))}))
        if p == '/api/regression':
            return self._send(200, json.dumps(core.regression()))
        if p.startswith('/api/verification/'):
            v = core.get(p[len('/api/verification/'):])
            if not v: return self._send(404, '{"error":"no such verification"}')
            return self._send(200, json.dumps(v, default=str))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if p == '/api/verify':
            claim = b.get('claim', '').strip()
            if not claim: return self._send(400, '{"error":"empty claim"}')
            # auth: verification is expensive — marshal key required for API use
            key = b.get('key') or self.headers.get('X-Marshal-Key','')
            if not mesh.check_key(key):
                mesh.emit('audit', 'lean', {'denied': 'bad-key'})
                return self._send(403, '{"error":"marshal key required"}')
            vid = core.new_vid()
            # run inline — lean compile is fast for our fragment; async via thread for UI
            import threading
            holder = {}
            def work():
                holder['v'] = core.verify_claim(claim, source=b.get('source','api'),
                    context=b.get('context',''), vid=vid,
                    max_corrections=int(b.get('max_corrections', 3)),
                    timeout=int(b.get('timeout', 60)))
                mesh.emit('lean.verify', 'lean', {'vid': vid, 'status': holder['v']['status']}, task_id=vid)
                mesh.record_experiment(vid, 'lean', 'verify', {'claim': claim[:100]},
                                       holder['v']['status'], None)
            t = threading.Thread(target=work, daemon=True); t.start()
            return self._send(202, json.dumps({'verification_id': vid, 'status': 'PENDING_FORMALIZATION'}))
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Lean Engine on :{PORT} — Lean {core.toolchain().get("lean")}')
    srv.serve_forever()
