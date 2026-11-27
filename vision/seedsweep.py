#!/usr/bin/env python3
"""SEED-SWEEP ENGINE — spec-driven visual generation + verification.
Pipeline: requirements -> N candidates (real backend) -> structured eval
-> transparent scoring -> ranking -> preserved evidence.
Backend labels are NEVER blurred: HOSTED_NEURAL_MODEL | LOCAL_NEURAL_MODEL |
PROCEDURAL_RENDERER | PROCEDURAL_FALLBACK(degraded)."""
import os, sys, json, time, hashlib, threading, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, veval
from PIL import Image
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'vision.db')
JOBS = {}          # sweep_id -> job state (cancellation flags)
LOCK = threading.Lock()

def _id(p): return p+'-'+hashlib.md5(f'{time.time()}{os.urandom(6).hex()}'.encode()).hexdigest()[:10]
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for ch in iter(lambda:f.read(1<<20),b''): h.update(ch)
    return h.hexdigest()

def db():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS sweeps(
        id TEXT PRIMARY KEY, prompt TEXT, spec TEXT, status TEXT,
        candidates INT, done INT, best TEXT, ts REAL, done_ts REAL,
        metrics TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS sweep_candidates(
        sweep TEXT, seed INT, backend TEXT, path TEXT, sha256 TEXT,
        score REAL, eval TEXT, rank INT, error TEXT, ts REAL)''')
    # Phase 11: persistent async job -> experiment mapping (survives restart)
    c.execute('''CREATE TABLE IF NOT EXISTS sweep_jobs(
        job_id TEXT PRIMARY KEY, exp_id TEXT, status TEXT,
        ts REAL, done_ts REAL)''')
    # provenance columns (added to pre-existing DBs via guarded ALTER)
    for col,typ in (('seed_requested','INT'),('attempts','INT'),
                    ('provider_request_id','TEXT')):
        try: c.execute(f'ALTER TABLE sweep_candidates ADD COLUMN {col} {typ}')
        except sqlite3.OperationalError: pass
    return c

def recover_interrupted():
    """Called at server start: any sweep still 'running' in the DB belongs to a
    dead process — mark it interrupted so history is honest, not lost."""
    with db() as c:
        n=c.execute("UPDATE sweeps SET status='interrupted', done_ts=? WHERE status='running'",
                    (time.time(),)).rowcount
        c.execute("UPDATE sweep_jobs SET status='interrupted', done_ts=? WHERE status='running'",
                  (time.time(),))
    return n

BACKEND_CLASS={'pollinations':'HOSTED_NEURAL_MODEL','procedural':'PROCEDURAL_RENDERER',
               'procedural-fallback':'PROCEDURAL_FALLBACK'}

# ---------------- structured evaluation ----------------
SHAPE_WORDS={'circle':'circle','disc':'circle','square':'square','cube':'cube',
             'rect':'square','triangle':'triangle'}

def _color_mask(im, color, tol=70):
    from geo import hx
    return veval._mask_color(im, hx(color) if isinstance(color,str) else color, tol)

def _metrics(im, req):
    """evaluate one image vs requirements -> list of metric dicts"""
    H,W,_=im.shape; M=[]
    def add(name,expected,actual,ok,conf,method,limits):
        M.append({'metric':name,'expected':expected,'actual':actual,
                  'pass':bool(ok) if ok is not None else None,
                  'confidence':conf,'method':method,'limitations':limits})
    # background
    if req.get('background'):
        bv=req['background'].lower()
        border=np.concatenate([im[0].reshape(-1,3),im[-1].reshape(-1,3),
                               im[:,0].reshape(-1,3),im[:,-1].reshape(-1,3)])
        mean=border.mean(0)
        if bv in('white','light'):
            ok=float(mean.mean())>180; act=[round(float(x),1) for x in mean]
            add('background','bright/white',act,ok,0.9,'border-pixel-mean','uniform bg assumed')
        elif bv in('dark','black'):
            ok=float(mean.mean())<60; add('background','dark',round(float(mean.mean()),1),ok,0.9,'border-pixel-mean','')
        else: add('background',bv,'UNVERIFIED',None,0.0,'no-matcher','color name not mapped')
    # objects
    color_names={'red':(220,40,40),'blue':(70,110,220),'green':(50,170,90),
                 'yellow':(230,190,50),'white':(235,235,235),'black':(25,25,30),
                 'orange':(230,130,40),'purple':(130,70,180),'gray':(130,130,135),
                 'brown':(125,85,50),'pink':(230,140,180),'teal':(40,150,150),
                 'navy':(30,50,90),'beige':(220,205,180)}
    for o in req.get('objects',[]):
        col=o.get('color'); cname=(o.get('type') or o.get('name') or '?')
        if not col or col.lower() not in color_names:
            add(f'object:{cname}','present','UNVERIFIED',None,0.0,'no-color-map','color not in palette')
            continue
        m=_color_mask(im,color_names[col.lower()],tol=o.get('tol',80))
        cnt,cents=veval._components(m)
        frac=float(m.mean())
        exp_cnt=o.get('count')
        if exp_cnt is not None:
            ok = cnt==exp_cnt if exp_cnt>0 else cnt==0
            add(f'count:{cname}:{col}',exp_cnt,cnt,ok,0.75 if cnt<=3 else 0.5,
                'color-mask blob count','blobs merge when objects touch/similar colors')
        # position
        if o.get('region') or o.get('position'):
            pos=o.get('position','')
            if cents:
                cx,cy=cents[0][0],cents[0][1]
                ok=None
                if 'upper' in pos or 'top' in pos: ok=cy<0.4
                elif 'lower' in pos or 'bottom' in pos: ok=cy>0.6
                elif 'left' in pos: ok=cx<0.4
                elif 'right' in pos: ok=cx>0.6
                elif 'center' in pos: ok=0.35<cx<0.65 and 0.35<cy<0.65
                add(f'position:{cname}',pos or o.get('region'),[round(cx,2),round(cy,2)],ok,0.6,'centroid', 'single-blob assumption')
        # shape classification (heuristic)
        if o.get('shape') or SHAPE_WORDS.get(cname.lower()):
            want=SHAPE_WORDS.get(o.get('shape') or cname.lower())
            ys,xs=np.where(m)
            if len(xs)>50:
                bw,bh=xs.max()-xs.min()+1,ys.max()-ys.min()+1
                fill=frac*W*H/(bw*bh) if bw*bh else 0
                guess='circle' if 0.6<fill<0.9 else ('square' if fill>0.9 else 'irregular')
                conf=0.55 if want!=guess else 0.4
                add(f'shape:{cname}',want,guess,want==guess,conf,
                    'bbox-fill heuristic','cannot distinguish cube/3D; semantic ID impossible')
    # relationships
    for r in req.get('relationships',[]):
        subj,rel,obj=r.get('subject'),r.get('relation'),r.get('object')
        def centroid_of(name):
            for o in req.get('objects',[]):
                if (o.get('type') or o.get('name'))==name and o.get('color','').lower() in color_names:
                    mm=_color_mask(im,color_names[o['color'].lower()],tol=o.get('tol',80))
                    _,cc=veval._components(mm)
                    return cc[0][:2] if cc else None
            return None
        A=centroid_of(subj); B=centroid_of(obj)
        if A and B:
            dx,dy=B[0]-A[0],B[1]-A[1]
            ok={'above':dy>0.05,'below':dy<-0.05,'left_of':dx>0.05,
                'right_of':dx<-0.05,'near':(dx*dx+dy*dy)**.5<0.35}.get(rel)
            add(f'relation:{subj}-{rel}-{obj}',rel,{'dx':round(dx,2),'dy':round(dy,2)},
                ok,0.6,'centroid geometry','centroid!=extent; overlapping objects ambiguous')
        else:
            add(f'relation:{subj}-{rel}-{obj}',rel,'UNVERIFIED',None,0.0,'missing-color','object color unmapped')
    return M

def detect_conflicts(req):
    """contradictory requirements on same object (Test F)."""
    conflicts=[]
    objs=req.get('objects',[])
    for i,a in enumerate(objs):
        for b in objs[i+1:]:
            same=(a.get('type') or a.get('name'))==(b.get('type') or b.get('name'))
            if same and a.get('color') and b.get('color') and a['color']!=b['color']:
                conflicts.append(f"object '{a.get('type') or a.get('name')}': color {a['color']} vs {b['color']}")
    return conflicts

WEIGHTS={'object_presence':25,'object_count':20,'position':15,'color_accuracy':15,
         'shape_accuracy':10,'spatial_relationship':10,'background':5}

def score(metrics, weights=None):
    w=weights or WEIGHTS; buckets={k:[] for k in w}
    for m in metrics:
        if m['pass'] is None: continue
        key=('background' if m['metric'].startswith('background') else
             'spatial_relationship' if m['metric'].startswith('relation') else
             'object_count' if m['metric'].startswith('count') else
             'position' if m['metric'].startswith('position') else
             'shape_accuracy' if m['metric'].startswith('shape') else
             'color_accuracy' if m['metric'].startswith('object') else 'object_presence')
        buckets[key].append(m)
    total=0; detail={}
    for k,wt in w.items():
        ms=buckets[k]
        if not ms: detail[k]={'score':None,'weight':wt,'note':'no metrics'}; continue
        sc=sum(1 for m in ms if m['pass'])/len(ms)
        # confidence-weighted
        cw=sum(m['pass']*m['confidence'] for m in ms)/max(1e-9,sum(m['confidence'] for m in ms))
        detail[k]={'score':round(cw*100,1),'weight':wt,'n':len(ms)}
        total+=cw*wt
    return round(total,1),detail

# ---------------- sweep runner ----------------
def run_sweep(prompt, spec, candidates=5, start_seed=None, width=512, height=512,
              max_seconds=600, concurrency=1, cancel_event=None, backend_pref=None,
              job_id=None):
    """spec = structured requirements dict. Returns experiment record.
    Phase 11: persists 'running' state + per-candidate rows incrementally so a
    restart never destroys experiment identity or partial results."""
    t0=time.time(); exp_id=_id('sweep')
    conflicts=detect_conflicts(spec)
    if conflicts:
        return {'id':exp_id,'status':'SPEC_CONFLICT','conflicts':conflicts,
                'note':'contradictory requirements — no generation attempted'}
    # persistent identity FIRST: sweep row 'running' + job->exp link
    with db() as c:
        c.execute('INSERT OR REPLACE INTO sweeps VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (exp_id,prompt,json.dumps(spec),'running',candidates,0,None,t0,None,
                   json.dumps({'note':'in progress — partial candidates may exist'})))
        if job_id:
            c.execute('INSERT OR REPLACE INTO sweep_jobs VALUES(?,?,?,?,?)',
                      (job_id,exp_id,'running',t0,None))
    seed0=start_seed if start_seed is not None else int(time.time())%100000
    results=[]; req_count=0; fail_count=0
    for i in range(min(candidates,20)):
        if cancel_event and cancel_event.is_set(): break
        if time.time()-t0>max_seconds: break
        seed=seed0+i*104729
        # neural retry: if preferred backend is neural and we got fallback, retry once
        attempt=0
        for attempt in range(2):
            try:
                req_seed=seed+attempt   # requested seed for THIS attempt
                gens=core.generate(prompt,w=width,h=height,seed=req_seed,
                                   variations=1,backend=backend_pref or core.GEN_BACKEND)
                g=gens[0]; req_count+=1
                if g['backend']!='procedural-fallback' or attempt==1 or (backend_pref or core.GEN_BACKEND)!='pollinations':
                    break
                time.sleep(4)   # rate-limit backoff before retry
            except Exception:
                if attempt==1: raise
                time.sleep(4)
        prov_id=None; prov_note='provider returns image bytes only — no request id'
        try:
            path=g['path']; err=g.get('error')
            try:
                im=np.array(Image.open(path).convert('RGB')).astype(int)
                metrics=_metrics(im,spec); sc,det=score(metrics)
                results.append({'i':i,'seed':g.get('seed',req_seed),'seed_requested':req_seed,
                                'attempts':attempt+1,'backend':g['backend'],
                                'provider_request_id':prov_id,'provider_request_id_note':prov_note,
                                'backend_class':BACKEND_CLASS.get(g['backend'],'UNKNOWN'),
                                'path':path,'sha256':sha(path),'score':sc,
                                'score_detail':det,'metrics':metrics,'error':err})
            except Exception as e:
                fail_count+=1
                results.append({'i':i,'seed':seed,'seed_requested':req_seed,'attempts':attempt+1,
                                'backend':g.get('backend'),'provider_request_id':prov_id,
                                'path':path,'error':'eval-failed: '+str(e)[:150]})
        except Exception as e:
            fail_count+=1; req_count+=1
            results.append({'i':i,'seed':seed,'seed_requested':req_seed,'attempts':attempt+1,
                            'provider_request_id':prov_id,
                            'error':str(e)[:200],'backend':'NONE'})
        # incremental persistence: candidate survives a mid-sweep crash
        r=results[-1]
        with db() as c:
            c.execute('INSERT INTO sweep_candidates(sweep,seed,backend,path,sha256,score,eval,rank,error,ts,seed_requested,attempts,provider_request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (exp_id,r.get('seed'),r.get('backend'),r.get('path'),r.get('sha256'),
                       r.get('score'),json.dumps(r.get('metrics'))[:8000] if r.get('metrics') else None,
                       r.get('rank'),r.get('error'),time.time(),
                       r.get('seed_requested'),r.get('attempts'),r.get('provider_request_id')))
            c.execute('UPDATE sweeps SET done=?, metrics=? WHERE id=?',
                      (len(results),json.dumps({'partial':True,'requests':req_count}),exp_id))
        # rate-limit courtesy: pollinations ~1req/3s observed
        time.sleep(1.0)
    # ranking
    scored=[r for r in results if 'score' in r]
    scored.sort(key=lambda r:-r['score'])
    for rank,r in enumerate(scored): r['rank']=rank+1
    best=scored[0] if scored else None; worst=scored[-1] if scored else None
    rec={'id':exp_id,'prompt':prompt,'spec':spec,'status':'done',
         'candidates_requested':candidates,'candidates_generated':len(results),
         'provider_requests':req_count,'failed_requests':fail_count,
         'seed_start':seed0,'seed_step':104729,'width':width,'height':height,
         'backend_pref':backend_pref or core.GEN_BACKEND,
         'seed_determinism':'pollinations accepts seed param; reproducibility NOT guaranteed by provider',
         'best':best['path'] if best else None,'worst':worst['path'] if worst else None,
         'results':results,'duration_s':round(time.time()-t0,1),
         'weights':WEIGHTS,
         'limitations':['color-mask counting merges adjacent same-color objects',
                        'shape classification is bbox heuristic, not semantic',
                        'procedural-fallback candidates are NOT neural generations',
                        'high score != verified correctness — critical failures stay visible'],
         'ts':t0}
    # persist final state (candidates already written incrementally)
    with db() as c:
        c.execute('UPDATE sweeps SET status=?, done=?, best=?, done_ts=?, metrics=? WHERE id=?',
                  (rec['status'],len(results),rec['best'],time.time(),
                   json.dumps({'duration_s':rec['duration_s'],'requests':req_count,'failures':fail_count}),exp_id))
        if job_id:
            c.execute('UPDATE sweep_jobs SET status=?, done_ts=? WHERE job_id=?',
                      ('done',time.time(),job_id))
        else:
            c.execute('INSERT OR REPLACE INTO sweep_jobs VALUES(?,?,?,?,?)',
                      (exp_id,exp_id,'done',t0,time.time()))
    JOBS[exp_id]={'status':'done','cancel':cancel_event}
    return rec

def get_sweep(sid):
    # resolve async job id -> experiment id (persistent sweep_jobs first,
    # then legacy in-memory JOBS, then direct experiment id)
    with db() as c:
        j=c.execute('SELECT * FROM sweep_jobs WHERE job_id=?',(sid,)).fetchone()
        if j and j['exp_id']: sid=j['exp_id']
    jm=JOBS.get(sid)
    if jm and jm.get('result') and jm['result'].get('id'):
        sid=jm['result']['id']
    with db() as c:
        s=c.execute('SELECT * FROM sweeps WHERE id=?',(sid,)).fetchone()
        if not s:
            # job exists but no experiment row (e.g. SPEC_CONFLICT) — honest stub
            j2=c.execute('SELECT * FROM sweep_jobs WHERE exp_id=?',(sid,)).fetchone()
            if j2: return {'id':sid,'status':j2['status'] or 'unknown','job_id':j2['job_id'],
                           'candidates':[],'note':'no experiment record'}
            return None
        cands=[dict(r) for r in c.execute('SELECT * FROM sweep_candidates WHERE sweep=? ORDER BY rank',(sid,)).fetchall()]
    d=dict(s); d['candidates']=cands
    return d

def cancel(sid):
    j=JOBS.get(sid)
    if j and j.get('cancel'): j['cancel'].set(); return True
    return False

def run_async(**kw):
    sid=_id('sweepjob'); ev=threading.Event()
    JOBS[sid]={'status':'running','cancel':ev,'result':None}
    # persist job identity immediately so restart can't orphan it
    with db() as c:
        c.execute('INSERT OR REPLACE INTO sweep_jobs VALUES(?,?,?,?,?)',
                  (sid,None,'running',time.time(),None))
    def work():
        try:
            res=run_sweep(cancel_event=ev,job_id=sid,**kw)
            JOBS[sid]['result']=res
            if res.get('id'):
                with db() as c:
                    c.execute('UPDATE sweep_jobs SET exp_id=?, status=?, done_ts=? WHERE job_id=?',
                              (res['id'],res.get('status','done'),time.time(),sid))
        except Exception as e:
            JOBS[sid]['result']={'status':'error','error':str(e)[:300]}
            with db() as c:
                c.execute("UPDATE sweep_jobs SET status='error', done_ts=? WHERE job_id=?",
                          (time.time(),sid))
        JOBS[sid]['status']='done'
    threading.Thread(target=work,daemon=True).start()
    return sid
