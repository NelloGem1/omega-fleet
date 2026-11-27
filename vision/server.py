#!/usr/bin/env python3
"""OMEGA VISION — HTTP server. Port 8908."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'mesh'))
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote
import core, mesh
import geo, objects, vscene, veval, seedsweep, authz
try:
    import vworld
except Exception:
    vworld = None

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8908
INDEX = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read() \
    if os.path.exists(os.path.join(HERE, 'index.html')) else '<h1>OMEGA Vision</h1>'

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
            return self._send(200, '{"ok":true,"service":"vision","backend":"pollinations+procedural"}')
        if p == '/api/capabilities':
            return self._send(200, json.dumps({
                'image_gen_model': 'pollinations.ai hosted pretrained (Flux-class) — real external model',
                'procedural_fallback': 'PIL parametric — NOT a learned model',
                'object_detection': 'NONE — no CV model/DL framework on host',
                'training_pipeline': 'NONE — no torch/diffusers/GPU; LoRA = SPEC',
                'understanding': 'PIL+numpy pixel analysis (colors/brightness/edges/composition)',
                'dataset': 'image_dataset/ structure + sqlite registry'}))
        if p == '/api/concepts': return self._send(200, json.dumps({'concepts': core.concepts()}))
        if p == '/api/objects': return self._send(200, json.dumps({'objects': sorted(objects.OBJECTS),
            'primitives': ['point','line','poly','circle','ellipse','rect','arc','transform']}))
        if p == '/api/dataset': return self._send(200, json.dumps(core.dataset_stats()))
        if p == '/api/images':
            return self._send(200, json.dumps({'images': core.search(q.get('q'))}, default=str))
        if p == '/api/lessons': return self._send(200, json.dumps({'lessons': core.lessons()}))
        if p.startswith('/api/auth/status/'):
            rid = p.rsplit('/',1)[-1]
            # GET requires ?key= query param
            k2 = q.get('key','')
            if not mesh.check_key(k2):
                return self._send(403, '{"error":"marshal key required"}')
            r = authz.get_status(rid)
            if not r: return self._send(404, '{"error":"no such request"}')
            return self._send(200, json.dumps(r, default=str))
        if p == '/api/vision/metrics':
            with seedsweep.db() as c:
                sweeps=c.execute('SELECT COUNT(*) n, SUM(done) d FROM sweeps').fetchone()
                cands=c.execute('SELECT COUNT(*) n, SUM(CASE WHEN backend=\'pollinations\' THEN 1 ELSE 0 END) neural, SUM(CASE WHEN backend LIKE \'procedural%\' THEN 1 ELSE 0 END) proc FROM sweep_candidates').fetchone()
            return self._send(200, json.dumps({'sweeps':dict(sweeps) if sweeps else {},
                'candidates':dict(cands) if cands else {}}))
        if p.startswith('/api/seed-sweep/') and p.count('/')==3:
            sid=p.rsplit('/',1)[-1]
            r=seedsweep.get_sweep(sid)
            if not r: return self._send(404,'{"error":"no such sweep"}')
            slim={k:v for k,v in r.items() if k!='candidates'}
            slim['candidate_count']=len(r.get('candidates',[]))
            return self._send(200, json.dumps(slim,default=str))
        if p.startswith('/api/seed-sweep/') and p.endswith('/results'):
            sid=p.split('/')[-2]
            r=seedsweep.get_sweep(sid)
            if not r: return self._send(404,'{"error":"no such sweep"}')
            return self._send(200, json.dumps({'id':sid,'results':r.get('candidates',[])},default=str))
        if p.startswith('/api/image/'):
            iid = p[10:]
            with core.db() as c:
                r = c.execute('SELECT * FROM images WHERE id=?',(iid,)).fetchone()
            if not r: return self._send(404,'{"error":"no such image"}')
            return self._send(200, json.dumps(dict(r), default=str))
        if p.startswith('/file/'):
            rel = p[5:]
            # serve from vision dir or dataset
            for base in (HERE, core.DS):
                fp = os.path.normpath(os.path.join(base, rel))
                if fp.startswith(base) and os.path.isfile(fp):
                    ext = os.path.splitext(fp)[1].lower()
                    ct = {'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg',
                          '.webp':'image/webp','.json':'application/json'}.get(ext,'application/octet-stream')
                    return self._send(200, open(fp,'rb').read(), ct)
            return self._send(404, 'not found', 'text/plain')
        return self._send(404, 'not found')

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        b = self._body()
        key = b.get('key') or self.headers.get('X-Marshal-Key','')
        if p == '/api/ingest':
            src = b.get('source',''); lic = b.get('license','unknown')
            if not os.path.isdir(src): return self._send(400, '{"error":"bad source dir"}')
            return self._send(200, json.dumps(core.ingest_source(src, b.get('tag','import'), lic, bool(b.get('train_ok')))))
        if p == '/api/generate':
            if not mesh.check_key(key):
                mesh.emit('audit','vision',{'denied':'bad-key'})
                return self._send(403, '{"error":"marshal key required"}')
            prompt = (b.get('prompt') or '').strip()
            if not prompt: return self._send(400, '{"error":"empty prompt"}')
            res = core.generate(prompt, b.get('negative',''),
                int(b.get('width',512)), int(b.get('height',512)),
                b.get('seed'), b.get('backend'), int(b.get('variations',1)))
            mesh.emit('vision.generate','vision',{'prompt':prompt[:100],'backend':res[0]['backend']})
            mesh.record_experiment(res[0]['id'],'vision','generate',{'prompt':prompt[:80]},res[0]['backend'],None)
            return self._send(200, json.dumps({'generations': res}, default=str))
        if p == '/api/eval':
            # evaluate a stored generation against a spec
            gid = b.get('gen_id','')
            with core.db() as c:
                g = c.execute('SELECT * FROM generations WHERE id=?',(gid,)).fetchone()
                im = c.execute('SELECT * FROM images WHERE id=?',(gid,)).fetchone()
            if not g: return self._send(404,'{"error":"no such generation"}')
            rec = {'id':gid,'prompt':g['prompt'],'backend':g['backend'],
                   'analysis': json.loads(im['analysis']) if im and im['analysis'] else {}}
            spec = b.get('spec') or {}
            ev = core.eval_image(rec, spec)
            with core.db() as c:
                c.execute('UPDATE generations SET eval=? WHERE id=?',(json.dumps(ev),gid))
            return self._send(200, json.dumps(ev))
        if p == '/api/improve':
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            idea = (b.get('idea') or '').strip()
            spec = b.get('spec') or {}
            if not idea and not spec.get('prompt'): return self._send(400,'{"error":"empty idea"}')
            spec.setdefault('prompt', idea)
            return self._send(200, json.dumps(core.improve_loop(idea, spec, int(b.get('max_iter',3))), default=str))
        if p == '/api/split':
            return self._send(200, json.dumps(core.split_dataset()))
        if p == '/api/construct':
            # render a constructed object OR a composed multi-layer scene -> PNG
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            import time as _t
            outdir = os.path.join(HERE, 'outputs'); os.makedirs(outdir, exist_ok=True)
            t0=_t.time()
            if b.get('scene'):
                im, placed = vscene.compose(b['scene'], int(b.get('width',960)), int(b.get('height',540)),
                                            seed=int(b.get('seed',0) or 0))
                kind='scene'
            else:
                kind=b.get('kind','bird')
                obj=objects.construct(kind, x=0, y=0, s=float(b.get('scale',1.0)), **{k:v for k,v in b.items() if k in ('col','body','wing','crown','trunk','walls','glass','pose','floors','teeth')})
                W=int(b.get('width',512)); H=int(b.get('height',512))
                # place object via bbox centering
                bb=obj['bbox']; cx=(bb[0]+bb[2])/2; cy=(bb[1]+bb[3])/2
                t=geo.T(x=W/2-cx, y=H*0.72-cy, s=1.0)
                obj2=dict(obj); obj2['shapes']=[dict(s,t=t) for s in obj['shapes']]
                im=objects.render_object(obj2,W,H,bg=b.get('bg'))
                placed=[{'kind':kind,'components':obj['components']}]
            fn=f"construct-{int(_t.time())}-{os.getpid()}.png"
            fp=os.path.join(outdir,fn); im.save(fp)
            dt=round(_t.time()-t0,2)
            mesh.emit('vision.construct','vision',{'kind':kind})
            return self._send(200, json.dumps({'file':fn,'kind':kind,'ms':int(dt*1000),
                'dims':list(im.size),'placed':placed,'url':f'/file/outputs/{fn}'}))
        if p == '/api/eval_construct':
            # evaluate a constructed output file against a visual spec
            rel=b.get('file','')
            fp=os.path.normpath(os.path.join(HERE,rel))
            if not fp.startswith(HERE) or not os.path.isfile(fp):
                return self._send(404,'{"error":"file not found"}')
            ev=veval.evaluate_image(fp, b.get('spec') or {})
            return self._send(200, json.dumps(ev))
        if p == '/api/eval_spatial':
            # relational spec eval: object counts + above/below/left/right
            rel=b.get('file','')
            fp=os.path.normpath(os.path.join(HERE,rel))
            if not fp.startswith(HERE) or not os.path.isfile(fp):
                return self._send(404,'{"error":"file not found"}')
            return self._send(200, json.dumps(veval.eval_spatial(fp, b.get('spec') or {})))
        if p == '/api/vlm':
            # semantic description via VLM backend — honest status labels
            import vlm
            rel=b.get('file','')
            fp=os.path.normpath(os.path.join(HERE,rel))
            if not fp.startswith(HERE) or not os.path.isfile(fp):
                return self._send(404,'{"error":"file not found"}')
            return self._send(200, json.dumps(vlm.describe(fp, b.get('backend','pollinations'), b.get('prompt'))))
        if p == '/api/seed-sweep':
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            prompt=(b.get('prompt') or '').strip()
            spec=b.get('requirements') or b.get('spec') or {}
            if not prompt and not spec: return self._send(400,'{"error":"empty prompt/spec"}')
            sid=seedsweep.run_async(prompt=prompt,spec=spec,
                candidates=int(b.get('candidates',5)),
                start_seed=b.get('starting_seed'),
                width=int(b.get('width',512)),height=int(b.get('height',512)),
                max_seconds=int(b.get('max_seconds',600)),
                backend_pref=b.get('backend'))
            mesh.emit('vision.seed_sweep','vision',{'id':sid,'candidates':b.get('candidates',5)})
            return self._send(202, json.dumps({'sweep_id':sid,'status':'running'}))
        if p.startswith('/api/seed-sweep/') and p.endswith('/cancel'):
            sid=p.split('/')[-2]
            ok=seedsweep.cancel(sid)
            return self._send(200 if ok else 404, json.dumps({'cancelled':ok}))
        if p == '/api/world':
            # Module 10: build a scene graph from a placement spec
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            if vworld is None: return self._send(503, '{"error":"vworld unavailable"}')
            spec=b.get('scene') or {}
            sg=vworld.SceneGraph(spec.get('name','api_scene'),
                                 int(spec.get('W',960)),int(spec.get('H',540)))
            for o in spec.get('objects',[]):
                try:
                    e=vworld.place(o.get('kind','human'),float(o.get('x',480)),
                        float(o.get('y',400)),scale=float(o.get('scale',1.0)),
                        rot=float(o.get('rot',0.0)),pose=o.get('pose'),
                        anchor=o.get('anchor','bottom'),oid=o.get('oid'),
                        category=o.get('category'),depth=int(o.get('depth',1)),
                        provenance=o.get('provenance','api_spec'))
                    sg.add(e)
                except Exception as ex:
                    return self._send(400, json.dumps({'error':f'object {o.get("oid",o.get("kind"))}: {ex}'}))
            for r in spec.get('rels',[]):
                sg.declared.append({'a':r.get('a'),'b':r.get('b'),'type':r.get('type'),
                                    'note':r.get('note',''),'provenance':'api_spec',
                                    **{k:r[k] for k in ('a_comp','b_comp') if r.get(k)}})
            out={'graph':sg.to_dict()}
            if b.get('render'):
                fn=f"world-{int(__import__('time').time())}.png"
                fp=os.path.join(HERE,'outputs',fn); os.makedirs(os.path.dirname(fp),exist_ok=True)
                sg.render(fp); out['file']=fn; out['url']=f'/file/outputs/{fn}'
            mesh.emit('vision.world','vision',{'objects':len(sg.objects),'rels':len(sg.relations())})
            return self._send(200, json.dumps(out,default=str))
        if p == '/api/auth/request':
            # agent submits an operation request for human authorization
            if not mesh.check_key(key):
                mesh.emit('audit','vision',{'denied':'auth-request-bad-key'})
                return self._send(403, '{"error":"marshal key required"}')
            agent = b.get('agent') or 'unknown-agent'
            r = authz.create_request(agent, b.get('operation',''),
                permission=b.get('permission',''), provider=b.get('provider',''),
                est_cost=b.get('est_cost'), currency=b.get('currency',''),
                resources=b.get('resources'), params=b.get('params'),
                ttl=int(b.get('ttl', authz.DEFAULT_TTL)))
            mesh.emit('auth.request','vision',{'id':r.get('request_id'),'op':b.get('operation'),'agent':agent})
            return self._send(200 if 'request_id' in r else 400, json.dumps(r, default=str))
        if p == '/api/auth/pending':
            # human panel: list pending/approved requests (marshal key = dashboard credential)
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            return self._send(200, json.dumps({'requests': authz.list_pending()}, default=str))
        if p == '/api/auth/decide':
            # human decision: authorize | reject | cancel
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            r = authz.decide(b.get('request_id',''), b.get('decision',''),
                             approver=b.get('approver','human'))
            mesh.emit('auth.decide','vision',{'id':b.get('request_id'),'decision':b.get('decision')})
            return self._send(200 if 'error' not in r else 409, json.dumps(r, default=str))
        if p == '/api/auth/execute':
            # agent executes an APPROVED op — validated single-use, params-bound
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            r = authz.execute(b.get('request_id',''), b.get('params') or {})
            mesh.emit('auth.execute','vision',{'id':b.get('request_id'),'status':r.get('status')})
            return self._send(200 if r.get('status')=='executed' else
                              (r.get('status') if isinstance(r.get('status'),int) else 409),
                              json.dumps(r, default=str))
        if p.startswith('/api/auth/status/'):
            rid = p.rsplit('/',1)[-1]
            if not mesh.check_key(key):
                return self._send(403, '{"error":"marshal key required"}')
            r = authz.get_status(rid)
            if not r: return self._send(404, '{"error":"no such request"}')
            return self._send(200, json.dumps(r, default=str))
        if p == '/api/lesson':
            core.lesson(b.get('kind','note'), b.get('text',''))
            return self._send(200, '{"ok":true}')
        return self._send(404, 'not found')

if __name__ == '__main__':
    try:
        n = seedsweep.recover_interrupted()
        if n: print(f'[seedsweep] marked {n} interrupted sweep(s) from previous run')
    except Exception as e:
        print('[seedsweep] recovery check failed:', e)
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print(f'OMEGA Vision on :{PORT}')
    srv.serve_forever()
