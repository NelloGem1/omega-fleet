#!/usr/bin/env python3
"""OMEGA Proof of Capability Engine — HTTP server.
Port 8902. Serves UI + JSON API. Learner-controlled profiles."""
import os, sys, json, time, secrets, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import engine, examiners, credentials

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8902
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read()

def strip_problem(p):
    """Remove answers/hidden tests before sending to client."""
    if not p: return p
    return {k: v for k, v in p.items() if k not in ('answer', 'tests', 'rows', 'prob_full')}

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
        if p == '/' or p == '/index.html':
            return self._send(200, INDEX, 'text/html; charset=utf-8')
        if p == '/health': return self._send(200, '{"ok":true,"service":"omegaproof"}')
        if p == '/api/taxonomy':
            return self._send(200, json.dumps({'domains': {d: {'name': v['name'], 'skills': v['skills']} for d, v in engine.TAX['domains'].items()}}))
        if p == '/api/profile':
            learner = q.get('id', 'anonymous')
            return self._send(200, json.dumps(engine.profile(learner)))
        if p == '/api/frontier':
            learner = q.get('id', 'anonymous')
            sid = engine.frontier_skill(learner)
            return self._send(200, json.dumps({'skill': sid, 'meta': engine.SKILLS.get(sid) if sid else None}))
        if p == '/api/capabilities':
            # org discovery: find learners by demonstrated capability
            min_level = int(q.get('level', '1'))
            skill = q.get('skill', '')
            with engine.db() as c:
                rows = c.execute("SELECT state FROM sessions WHERE skill='__profile__'").fetchall()
            out = []
            for r in rows:
                prof = json.loads(r['state'])
                sk = prof.get('skills', {}).get(skill, {}) if skill else {}
                lvl = sk.get('level', 0)
                if skill and lvl < min_level: continue
                out.append({'learner': prof.get('learner'), 'skills': {k: v.get('level') for k, v in prof.get('skills', {}).items() if v.get('level',0) >= min_level}, 'updated': prof.get('updated')})
            return self._send(200, json.dumps({'query': {'skill': skill, 'min_level': min_level}, 'matches': out[:100]}))
        if p == '/api/credentials':
            learner = q.get('id', 'anonymous')
            with engine.db() as c:
                rows = c.execute('SELECT payload, sig, ts FROM credentials WHERE learner=? ORDER BY ts DESC', (learner,)).fetchall()
            return self._send(200, json.dumps([{'payload': json.loads(r['payload']), 'token': r['sig'], 'ts': r['ts']} for r in rows]))
        if p == '/api/verify':
            tok = q.get('token', '')
            return self._send(200, json.dumps(credentials.verify(tok)))
        if p == '/api/evidence':
            learner = q.get('id', 'anonymous')
            with engine.db() as c:
                rows = c.execute('SELECT * FROM evidence WHERE learner=? ORDER BY ts DESC', (learner,)).fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        if p == '/api/appeals':
            learner = q.get('id', 'anonymous')
            with engine.db() as c:
                rows = c.execute('SELECT * FROM appeals WHERE learner=? ORDER BY ts DESC', (learner,)).fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        if p == '/api/consistency':
            return self._send(200, json.dumps(examiners.consistency_check(q.get('id', 'anonymous'))))
        if p == '/api/audit':
            with engine.db() as c:
                rows = c.execute('SELECT * FROM audit ORDER BY ts DESC LIMIT 100').fetchall()
            return self._send(200, json.dumps([dict(r) for r in rows]))
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        if p == '/api/assess/start':
            learner = b.get('learner', 'anonymous')
            skill = b.get('skill')
            if skill and not engine.prereqs_met(learner, skill):
                return self._send(403, json.dumps({'error': 'prerequisites not met', 'skill': skill,
                    'missing': [x for x in engine.SKILLS[skill]['prereqs'] if engine.profile(learner)['skills'].get(x,{}).get('level',0)<1]}))
            res = engine.start_session(learner, skill)
            if not res: return self._send(400, json.dumps({'error': 'no assessable skills — complete prerequisites first'}))
            sess, prob = res
            return self._send(200, json.dumps({'session': sess, 'problem': strip_problem(prob)}))
        if p == '/api/assess/answer':
            res = engine.answer(b.get('session',''), b.get('answer',''))
            if not res: return self._send(404, json.dumps({'error':'bad session'}))
            if res.get('done'):
                # offer credential if level >= 2
                fin = res['done']
                if fin.get('level',0) >= 2:
                    tok, pay = credentials.issue(b.get('_learner','anonymous'), fin['skill'], fin['level'], fin['accuracy'], [], [], [])
                    with engine.db() as c:
                        c.execute('INSERT INTO credentials VALUES(?,?,?,?,?)',
                                  (pay['id'], pay['learner'], json.dumps(pay), tok, time.time()))
                    engine.audit(pay['learner'], 'credential', pay['id'])
                    res['credential'] = {'token': tok, 'payload': pay}
            return self._send(200, json.dumps(res))
        if p == '/api/evidence/submit':
            learner = b.get('learner','anonymous'); skill = b.get('skill','')
            if skill not in engine.SKILLS: return self._send(400, json.dumps({'error':'unknown skill'}))
            if not engine.prereqs_met(learner, skill):
                return self._send(403, json.dumps({'error':'prerequisites not met'}))
            body = b.get('body',''); title = b.get('title',''); url = b.get('url',''); kind = b.get('kind','document')
            h = engine.sha(json.dumps({'t':title,'b':body,'u':url}, sort_keys=True))
            ev = {'id': 'ev'+secrets.token_hex(6), 'learner': learner, 'skill': skill, 'kind': kind,
                  'title': title, 'body': body, 'url': url, 'hash': h, 'ts': time.time()}
            with engine.db() as c:
                hist = [dict(r) for r in c.execute('SELECT * FROM evidence WHERE learner=?', (learner,))]
                report = examiners.examine(ev, hist)
                status = 'pending_review' if report['needs_human'] else ('accepted' if report['consensus'] >= 0.6 else 'rejected')
                c.execute('INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?)',
                          (ev['id'], learner, skill, kind, json.dumps({'title':title,'body':body,'url':url})[:8000], h,
                           json.dumps(report), status, time.time()))
            # update profile on accepted evidence
            if status == 'accepted':
                prof = engine.profile(learner); sk = prof['skills'].setdefault(skill, {'level':0,'attempts':0,'confidence':0})
                sk['level'] = max(sk.get('level',0), 1); sk['confidence'] = min(0.99, sk.get('confidence',0)+0.2*report['consensus'])
                sk['last'] = time.time(); engine.save_profile(learner, prof)
            engine.audit(learner, 'evidence', f'{skill} {status} consensus={report["consensus"]}')
            return self._send(200, json.dumps({'evidence_id': ev['id'], 'status': status, 'report': report}))
        if p == '/api/appeal':
            aid = 'ap'+secrets.token_hex(6)
            with engine.db() as c:
                c.execute('INSERT INTO appeals VALUES(?,?,?,?,?,?,?)',
                          (aid, b.get('learner','anonymous'), b.get('target',''), b.get('reason',''), 'open', '', time.time()))
            engine.audit(b.get('learner','anonymous'), 'appeal', aid)
            return self._send(200, json.dumps({'appeal_id': aid, 'status':'open'}))
        if p == '/api/appeal/resolve':
            # marshal/human review endpoint — key in body
            if b.get('key') != open(os.path.join(HERE,'..','marshal.key')).read().strip():
                return self._send(403, json.dumps({'error':'marshal key required'}))
            with engine.db() as c:
                c.execute("UPDATE appeals SET status=?, resolution=? WHERE id=?",
                          (b.get('status','resolved'), b.get('resolution',''), b.get('id','')))
            return self._send(200, '{"ok":true}')
        return self._send(404, 'not found')

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Proof of Capability Engine on :{PORT}')
    srv.serve_forever()
