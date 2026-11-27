#!/usr/bin/env python3
"""OMEGA DATA FOUNDRY — HTTP server. Port 8904."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import core

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8904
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
        if p == '/health': return self._send(200, '{"ok":true,"service":"foundry"}')
        if p == '/api/stats': return self._send(200, json.dumps(core.stats()))
        if p == '/api/gaps': return self._send(200, json.dumps(core.gap_analysis()))
        if p == '/api/records':
            return self._send(200, json.dumps(core.search(q.get('modality'), q.get('label'), q.get('dataset'), int(q.get('limit', 100))), default=str))
        if p == '/api/export/jsonl':
            return self._send(200, core.export_jsonl(q.get('dataset')), 'application/x-ndjson')
        if p == '/api/export/csv':
            return self._send(200, core.export_csv(q.get('dataset')), 'text/csv')
        if p == '/api/integration':
            return self._send(200, open(os.path.join(HERE, 'INTEGRATION.md'), encoding='utf-8').read(), 'text/markdown')
        if p == '/api/audit':
            with core.db() as c:
                rows = c.execute('SELECT * FROM audit ORDER BY ts DESC LIMIT 100').fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if p == '/api/ingest':
            text = b.get('content', '')
            name = b.get('name', 'inline.txt')
            if not text: return self._send(400, '{"error":"empty content"}')
            return self._send(200, json.dumps(core.ingest_text(text, name, b.get('source'), b.get('dataset','default'))))
        if p == '/api/ingest/path':
            path = b.get('path','')
            if not os.path.isfile(path): return self._send(400, '{"error":"file not found"}')
            return self._send(200, json.dumps(core.ingest_path(path, b.get('source'), b.get('dataset','default'))))
        if p == '/api/review':
            core.flag_review(b.get('record',''), b.get('reason','manual'))
            return self._send(200, '{"ok":true}')
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Data Foundry on :{PORT}')
    srv.serve_forever()
