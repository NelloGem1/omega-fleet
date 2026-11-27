#!/usr/bin/env python3
"""COLLAB — OMEGA↔external-agent research protocol server. Port 8914.

All mutating endpoints require marshal.key. Agent identity is self-declared
in requests (documented limitation — no crypto binding to external agents).
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'mesh'))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import core as C
import agent_omega, agent_ext, cross as X, verify as V, report as R
import mesh

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8914
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read() \
    if os.path.exists(os.path.join(HERE, 'index.html')) else '<h1>COLLAB</h1>'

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
    def _key_ok(self, b):
        k = b.get('key') or self.headers.get('X-Marshal-Key', '')
        return mesh.check_key(k)

    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        q = dict(x.split('=', 1) for x in urlparse(self.path).query.split('&') if '=' in x)
        if p in ('/', '/index.html'):
            return self._send(200, INDEX, 'text/html; charset=utf-8')
        if p == '/health':
            return self._send(200, '{"ok":true,"service":"collab","port":8914}')
        if p == '/api/researches':
            return self._send(200, json.dumps({'researches': C.list_researches()}, default=str))
        if p.startswith('/api/research/'):
            rid = p.rsplit('/', 1)[-1]
            res = C.get_research(rid)
            if not res: return self._send(404, '{"error":"no such research"}')
            return self._send(200, json.dumps({
                'research': res,
                'documents': [{k: v for k, v in d.items() if k != 'doc'} |
                              {'claims': len(d['doc'].get('claims') or []),
                               'conclusion': (d['doc'].get('preliminary_conclusion') or '')[:200]}
                             for d in C.get_docs(rid)],
                'challenges': C.list_challenges(rid),
                'verifications': C.list_verifications(rid),
                'reports': [{k: v for k, v in r.items() if k != 'report'} |
                            {'question': r['report'].get('question'),
                             'verdict_reason': r['report'].get('verdict_reason')}
                           for r in C.get_reports(rid)],
                'audit': C.audit_log(50) if mesh.check_key(q.get('key', '')) else [],
            }, default=str))
        if p == '/api/audit':
            if not mesh.check_key(q.get('key', '')):
                return self._send(403, '{"error":"marshal key required"}')
            return self._send(200, json.dumps({'audit': C.audit_log(300)}, default=str))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if not self._key_ok(b):
            mesh.emit('audit', 'collab', {'denied': 'bad-key', 'path': p})
            return self._send(403, '{"error":"marshal key required"}')
        actor = b.get('actor') or 'operator'
        if p == '/api/research/create':
            rid, err = C.create_research(b.get('question', ''),
                                         b.get('objective', ''), actor)
            return self._send(200 if rid else 400,
                              json.dumps({'research_id': rid, 'error': err}))
        parts = p.strip('/').split('/')
        # actions encoded as /api/research/<id>/<action>
        if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'research':
            rid, action = parts[2], parts[3]
            res = C.get_research(rid)
            if not res: return self._send(404, '{"error":"no such research"}')
            if action == 'omega_findings':
                r = agent_omega.submit_findings(rid, res['question'],
                                                res.get('objective', ''), actor)
                return self._send(200 if 'error' not in r else 500, json.dumps(r, default=str))
            if action == 'external_doc':
                doc = b.get('doc')
                if isinstance(doc, str):
                    try: doc = json.loads(doc)
                    except Exception: return self._send(400, '{"error":"doc is not valid JSON"}')
                if not isinstance(doc, dict):
                    return self._send(400, '{"error":"doc must be a JSON object"}')
                r = agent_ext.import_doc(rid, doc, actor=actor)
                return self._send(200 if 'error' not in r else 400, json.dumps(r, default=str))
            if action == 'external_llm':
                # external agent draft via pollinations — NOT ChatGPT, honestly labeled
                doc, meta = agent_ext.llm_findings(res['question'],
                                                   res.get('objective', ''),
                                                   timeout=int(b.get('timeout', 90)))
                if doc is None:
                    return self._send(502, json.dumps({'error': 'LLM generation failed',
                                                       'meta': meta}))
                r = agent_ext.import_doc(rid, doc, actor='external_llm', agent='external')
                return self._send(200, json.dumps({'import': r, 'backend': meta}))
            if action == 'cross':
                challenger = b.get('challenger', 'omega')
                if challenger not in ('omega', 'external'):
                    return self._send(400, '{"error":"challenger must be omega|external"}')
                r = X.cross_examine(rid, challenger, actor)
                return self._send(200 if 'error' not in r else 400, json.dumps(r, default=str))
            if action == 'verify':
                r = V.verify_all(rid, actor)
                return self._send(200, json.dumps(r, default=str))
            if action == 'report':
                r, rep = R.build_report(rid, actor)
                if r is None: return self._send(404, json.dumps({'error': rep}))
                return self._send(200, json.dumps({'report': r, 'verdict': rep['verdict'],
                                                   'reason': rep['verdict_reason']}, default=str))
            if action == 'status':
                r = C.set_status(rid, b.get('status', ''), actor)
                return self._send(200 if r.get('ok') else 400, json.dumps(r))
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA COLLAB on :{PORT}')
    srv.serve_forever()
