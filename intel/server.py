#!/usr/bin/env python3
"""OMEGA Intel Core — HTTP server. Port 8903."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import core

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8903
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read()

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
        if p == '/health': return self._send(200, '{"ok":true,"service":"omegaintel"}')
        if p == '/api/architecture':
            return self._send(200, open(os.path.join(HERE, 'ARCHITECTURE.md'), encoding='utf-8').read(), 'text/markdown')
        if p == '/api/lessons':
            return self._send(200, json.dumps(core.recall_lessons(q.get('domain'), int(q.get('limit', 20)))))
        if p == '/api/metrics':
            return self._send(200, json.dumps(core.metrics_summary()))
        if p == '/api/problems':
            with core.db() as c:
                rows = c.execute('SELECT * FROM problems ORDER BY ts DESC LIMIT 50').fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        if p == '/api/audit':
            with core.db() as c:
                rows = c.execute('SELECT * FROM audit ORDER BY ts DESC LIMIT 100').fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if p == '/api/solve':
            stmt = b.get('statement', '').strip()
            if not stmt: return self._send(400, '{"error":"empty statement"}')
            prob, err = core.make_problem(stmt, domain=b.get('domain', 'general'),
                                          objective=b.get('objective'), source='api')
            if err: return self._send(422, json.dumps({'error': err}))
            r = core.run_problem(prob, workers=int(b.get('workers', 4)))
            return self._send(200, json.dumps(r, default=str))
        if p == '/api/benchmark':
            return self._send(200, json.dumps(core.benchmark()))
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Intel Core on :{PORT}')
    srv.serve_forever()
