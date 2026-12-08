#!/usr/bin/env python3
"""OMEGA CINEMA ENGINE — HTTP server. Port 8907.

STATUS: STUB. The full cinema pipeline (story -> storyboard -> audio ->
edit -> grade -> QA) lives on the remote fleet node; this snapshot only
ships the gateway registration. This service exists so the fleet deck
reports honest reachability — it does NOT render film.
"""
import os, json, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8907
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read() \
    if os.path.exists(os.path.join(HERE, 'index.html')) else '<h1>CINEMA</h1>'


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

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ('/', '/index.html'):
            return self._send(200, INDEX, 'text/html; charset=utf-8')
        if p == '/health':
            return self._send(200, json.dumps({'ok': True, 'service': 'cinema', 'stub': True}))
        if p == '/api/productions':
            return self._send(200, json.dumps({'productions': [], 'note': 'stub — pipeline not in this snapshot'}))
        return self._send(404, 'not found')


if __name__ == '__main__':
    print(f'OMEGA Cinema (stub) on :{PORT}')
    ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
