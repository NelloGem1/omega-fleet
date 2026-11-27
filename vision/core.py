#!/usr/bin/env python3
"""OMEGA VISION — Image Intelligence & Generation system.
Modules: visual concepts, dataset management, understanding (PIL+numpy),
generation (pollinations pretrained backend + procedural fallback),
evaluation, improvement loop. Honest capability labels throughout.
NO object-detection model on this host — detection is heuristic-only."""
import os, re, sys, json, time, hashlib, sqlite3, urllib.request, urllib.parse, random
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FLEET = os.path.dirname(HERE)
DS = os.path.join(HERE, 'image_dataset')
DB = os.path.join(HERE, 'vision.db')
GEN_BACKEND = 'pollinations'   # real pretrained model via HTTP
TIMEOUT = 90

def db():
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    c.execute('''CREATE TABLE IF NOT EXISTS images(
        id TEXT PRIMARY KEY, path TEXT, source TEXT, license TEXT,
        width INT, height INT, format TEXT, caption TEXT,
        analysis TEXT, dataset TEXT, train_eligible INT, ts REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS generations(
        id TEXT PRIMARY KEY, prompt TEXT, negative TEXT, backend TEXT,
        seed INT, settings TEXT, path TEXT, eval TEXT, ts REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS lessons(
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, text TEXT, ts REAL)''')
    return c

def _id(p): return p + '-' + hashlib.md5(f'{time.time()}{os.urandom(6).hex()}'.encode()).hexdigest()[:10]

# ---------- MODULE 2: visual concepts ----------
CONCEPTS = {
 'point':      {'dims':'0D','props':['x','y'],'desc':'coordinate location'},
 'line':       {'dims':'1D','props':['x1','y1','x2','y2','width','color'],'desc':'linear segment'},
 'curve':      {'dims':'1D','props':['control_points','tension','width','color'],'desc':'parametric curve'},
 'circle':     {'dims':'2D','props':['center','radius','fill','outline'],'desc':'round closed shape'},
 'square':     {'dims':'2D','props':['corner','side','fill','outline'],'desc':'4 equal sides, 90deg angles'},
 'triangle':   {'dims':'2D','props':['vertices[3]','fill','outline'],'desc':'3-sided polygon'},
 'polygon':    {'dims':'2D','props':['vertices[n]','fill','outline'],'desc':'n-sided closed shape'},
 'gradient':   {'dims':'2D','props':['stops[]','direction','space'],'desc':'multi-stop color field'},
 'shadow':     {'dims':'2D+','props':['caster','light_dir','softness','opacity'],'desc':'occlusion region'},
 'texture':    {'dims':'2D','props':['pattern','scale','tile'],'desc':'repeating surface detail'},
 'perspective':{'dims':'3D-proj','props':['vanishing_point','horizon','focal'],'desc':'depth projection'},
}
def concepts(): return CONCEPTS

# ---------- MODULE 4: image understanding (PIL+numpy, NO CV model) ----------
def analyze_image(path):
    """Honest pixel-level analysis: dims, dominant colors, brightness,
    edge density, composition hints. NO object detection — flagged."""
    im = Image.open(path); im.load()
    w, h = im.size
    rgb = im.convert('RGB').resize((min(256,w), min(256,h)))
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    # dominant colors via PIL quantize (C-fast) — top 5 palette entries
    try:
        q = rgb.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette()
        counts = sorted(q.getcolors(), reverse=True)[:5]
        dom = [{'rgb': pal[i*3:i*3+3], 'share': round(c/q.size[0]/q.size[1],3)}
               for c, i in counts]
    except Exception:
        dom = []
    bright = float(arr.mean())
    # edge density via numpy gradient
    gray = arr.mean(axis=2)
    gx = np.abs(np.diff(gray, axis=1)).mean(); gy = np.abs(np.diff(gray, axis=0)).mean()
    edges = float((gx+gy)/2)
    # composition: center-vs-edge brightness (subject-ish heuristic)
    gh, gw = gray.shape
    cy, cx = gh//2, gw//2
    r = min(20, gh//4, gw//4)
    center = float(gray[max(0,cy-r):cy+r, max(0,cx-r):cx+r].mean()) if gray.size and r > 0 else float(gray.mean())
    comp = 'center-weighted' if center > bright + 0.05 else ('edge-weighted' if center < bright - 0.05 else 'balanced')
    return {'width':w,'height':h,'format':Image.open(path).format,
            'dominant_colors':dom,'brightness':round(bright,3),
            'edge_density':round(edges,4),'composition':comp,
            'objects_detected':'NONE — no CV model on host (heuristics only)',
            'depth':'pixel-level only — no semantic scene understanding'}

# ---------- MODULE 3: dataset management ----------
SOURCES = [
    (r'C:\Users\neilh\scene-forge\vault', 'scene-forge-vault', 'repo-generated', False),
    (os.path.join(HERE,'image_dataset','generated'), 'self-generated', 'generated', False),
]
def ingest_source(src_dir, tag, license_, train_ok=False):
    """Register images from a directory into the dataset DB.
    Generated/unverified images are NEVER train-eligible by default."""
    n = 0
    for root,_,files in os.walk(src_dir):
        for fn in files:
            if not fn.lower().endswith(('.png','.jpg','.jpeg','.webp','.bmp','.gif')): continue
            p = os.path.join(root, fn)
            try:
                im = Image.open(p); w,h = im.size; fmt = im.format
            except Exception: continue
            iid = 'img-' + hashlib.md5(p.encode()).hexdigest()[:12]
            try:
                ana = analyze_image(p)
            except Exception:
                ana = {}
            cap = ''
            capf = os.path.join(DS,'captions', iid + '.txt')
            if os.path.exists(capf): cap = open(capf,encoding='utf-8').read().strip()
            with db() as c:
                c.execute('INSERT OR REPLACE INTO images VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                    (iid, p, tag, license_, w, h, fmt, cap,
                     json.dumps(ana)[:4000], 'raw', 1 if train_ok else 0, time.time()))
            n += 1
    return {'ingested': n, 'source': tag}

def dataset_stats():
    with db() as c:
        rows = c.execute('SELECT dataset, COUNT(*) n, SUM(train_eligible) te FROM images GROUP BY dataset').fetchall()
        return {'by_dataset': {r['dataset']: {'count': r['n'], 'train_eligible': r['te'] or 0} for r in rows},
                'total': c.execute('SELECT COUNT(*) FROM images').fetchone()[0]}

def split_dataset(frac=(0.7,0.15,0.15), seed=7):
    """Deterministic train/val/test split over train_eligible images only.
    Copies into dataset/{training,validation,testing}/ with manifest."""
    rnd = random.Random(seed)
    with db() as c:
        rows = [dict(r) for r in c.execute('SELECT * FROM images WHERE train_eligible=1')]
    rnd.shuffle(rows)
    n = len(rows); ntr = int(n*frac[0]); nva = int(n*frac[1])
    parts = {'training': rows[:ntr], 'validation': rows[ntr:ntr+nva], 'testing': rows[ntr+nva:]}
    manifest = {}
    for split, items in parts.items():
        out = []
        for it in items:
            dst = os.path.join(DS, split, os.path.basename(it['path']))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                if not os.path.exists(dst):
                    import shutil; shutil.copy2(it['path'], dst)
            except Exception: pass
            out.append({'id': it['id'], 'file': dst})
        json.dump(out, open(os.path.join(DS, split, 'manifest.json'),'w'), indent=1)
        manifest[split] = len(out)
    return {'split': manifest, 'note': 'only train_eligible=1 images included — generated images excluded by policy'}

# ---------- MODULE 5: generation engine (unified interface) ----------
def _proc(prompt, seed, w=512, h=512):
    """Procedural fallback — PIL parametric art. NOT a learned model."""
    rnd = random.Random(seed)
    im = Image.new('RGB', (w,h))
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    # mood from prompt keywords
    p = prompt.lower()
    bg = (10,14,30)
    if 'sunset' in p or 'dawn' in p or 'orange' in p: bg = (60,30,50)
    if 'forest' in p or 'green' in p: bg = (8,30,16)
    if 'ocean' in p or 'blue' in p: bg = (8,20,50)
    if 'night' in p or 'dark' in p: bg = (5,6,14)
    d.rectangle([0,0,w,h], fill=bg)
    for _ in range(3):  # gradient bands
        y0 = rnd.randint(0,h); bh = rnd.randint(40,h//3)
        c = tuple(min(255,x+rnd.randint(0,60)) for x in bg)
        d.rectangle([0,y0,w,min(h,y0+bh)], fill=c)
    # shapes from prompt
    if 'circle' in p: d.ellipse([w//4,h//4,3*w//4,3*h//4], fill=(255,200,90))
    if 'triangle' in p: d.polygon([(w//2,h//4),(w//4,3*h//4),(3*w//4,3*h//4)], fill=(200,80,255))
    if 'square' in p or 'box' in p: d.rectangle([w//3,h//3,2*w//3,2*h//3], fill=(80,200,255))
    for _ in range(20):  # stars/texture
        x,y = rnd.randint(0,w), rnd.randint(0,h)
        d.point((x,y), fill=(255,255,255))
    return im

def generate(prompt, negative='', w=512, h=512, seed=None, backend=None,
             variations=1, out_dir=None):
    """Unified generation interface. backend: 'pollinations' (real pretrained
    model) | 'procedural' (PIL fallback, clearly labeled). Returns records."""
    backend = backend or GEN_BACKEND
    seed = seed if seed is not None else random.randint(0, 2**31-1)
    out_dir = out_dir or os.path.join(DS,'generated')
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for i in range(max(1, min(variations, 4))):
        s = seed + i*7919
        gid = _id('gen')
        path = os.path.join(out_dir, f'{gid}.jpg')
        settings = {'width':w,'height':h,'seed':s,'nologo':True}
        if backend == 'pollinations':
            url = ('https://image.pollinations.ai/prompt/' +
                   urllib.parse.quote(prompt[:800]) +
                   f'?width={w}&height={h}&seed={s}&nologo=true')
            try:
                req = urllib.request.Request(url, headers={'User-Agent':'OMEGA-vision/1'})
                data = urllib.request.urlopen(req, timeout=TIMEOUT).read()
                if len(data) < 2000: raise ValueError('suspiciously small response')
                open(path,'wb').write(data)
                Image.open(path).verify()
            except Exception as e:
                # fallback to procedural — record degradation honestly
                _proc(prompt, s, w, h).save(path)
                backend_used = 'procedural-fallback'
                err = str(e)[:200]
            else:
                backend_used = 'pollinations'
                err = None
        else:
            _proc(prompt, s, w, h).save(path)
            backend_used = 'procedural'; err = None
        rec = {'id': gid, 'prompt': prompt, 'negative': negative,
               'backend': backend_used, 'requested_backend': backend,
               'seed': s, 'settings': settings, 'path': path,
               'license': 'generated — provenance: pollinations.ai (hosted pretrained model)',
               'train_eligible': 0, 'error': err, 'ts': time.time()}
        # auto-analysis
        try: rec['analysis'] = analyze_image(path)
        except Exception: rec['analysis'] = {}
        with db() as c:
            c.execute('INSERT INTO generations VALUES(?,?,?,?,?,?,?,?,?)',
                (gid, prompt, negative, backend_used, s, json.dumps(settings),
                 path, None, time.time()))
            c.execute('INSERT INTO images VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                (gid, path, 'self-generated', 'generated',
                 rec['analysis'].get('width',w), rec['analysis'].get('height',h),
                 'JPEG' if path.endswith('.jpg') else 'PNG', '',
                 json.dumps(rec['analysis'])[:4000], 'generated', 0, time.time()))
        results.append(rec)
    return results

# ---------- MODULE 7: evaluation ----------
def eval_image(gen_rec, spec):
    """Automated eval: what CAN be checked without a VLM."""
    checks = []
    ana = gen_rec.get('analysis') or {}
    # color consistency: requested colors present in dominant palette?
    want = spec.get('colors', [])
    if want and ana.get('dominant_colors'):
        dom = ana['dominant_colors']
        hits = 0
        for wc in want:
            wr,wg,wb = _col(wc)
            for d in dom:
                dr,dg,db = d['rgb']
                if abs(dr-wr)+abs(dg-wg)+abs(db-wb) < 120: hits += 1; break
        checks.append({'metric':'color_match','pass':hits>=max(1,len(want)//2),
                       'detail':f'{hits}/{len(want)} requested colors detected'})
    # resolution
    w,h = ana.get('width',0), ana.get('height',0)
    checks.append({'metric':'resolution','pass':w>=spec.get('min_w',256) and h>=spec.get('min_h',256),
                   'detail':f'{w}x{h}'})
    # brightness sanity (not black/white frame)
    b = ana.get('brightness',0)
    checks.append({'metric':'not_blank','pass':0.02 < b < 0.98,'detail':f'brightness={b}'})
    # prompt echo (weak proxy — flagged as such)
    checks.append({'metric':'prompt_recorded','pass':bool(gen_rec.get('prompt')),
                   'detail':'prompt stored; semantic match UNVERIFIED (no VLM)'})
    score = sum(1 for c in checks if c['pass'])/max(1,len(checks))
    return {'score': round(score,2), 'checks': checks,
            'unverifiable':['object_count','subject_accuracy','composition_quality','style_match — require vision-language model'],
            'needs_human_review': score < 0.99}

def _col(c):
    c = str(c).lower()
    named = {'red':(220,40,40),'blue':(40,80,220),'green':(40,180,80),
             'yellow':(230,200,40),'orange':(240,140,30),'purple':(140,60,220),
             'white':(240,240,240),'black':(20,20,20),'pink':(240,140,200),
             'cyan':(40,200,220),'gold':(220,180,60)}
    if c in named: return named[c]
    m = re.match(r'#?([0-9a-f]{6})', c)
    if m: return tuple(int(m.group(1)[i:i+2],16) for i in (0,2,4))
    return (128,128,128)

# ---------- MODULE 8: improvement loop ----------
def improve_loop(idea, spec, max_iter=3):
    """USER IDEA → spec → generate → eval → revise → compare."""
    history = []
    prompt = spec.get('prompt') or idea
    best = None
    for it in range(max_iter):
        gen = generate(prompt, negative=spec.get('negative',''),
                       w=spec.get('width',512), h=spec.get('height',512),
                       seed=spec.get('seed'))
        g = gen[0]
        ev = eval_image(g, spec)
        entry = {'iter': it, 'prompt': prompt, 'gen_id': g['id'],
                 'backend': g['backend'], 'eval': ev}
        history.append(entry)
        if best is None or ev['score'] > best['eval']['score']:
            best = entry
        if ev['score'] >= 0.99: break
        # revise prompt based on failed checks (rule-based)
        failed = [c['metric'] for c in ev['checks'] if not c['pass']]
        if 'color_match' in failed:
            cols = ', '.join(spec.get('colors',[])[:3])
            prompt = prompt + f', prominent {cols} colors'
        if 'not_blank' in failed:
            prompt = prompt + ', detailed, well-lit'
        if 'resolution' in failed:
            spec['min_w'], spec['min_h'] = 512, 512
        prompt = prompt + f' (attempt {it+2})'
        time.sleep(1)
    return {'best': best, 'history': history,
            'note': 'max 3 iterations; model NOT retrained — prompt/config revision only'}

def search(q):
    with db() as c:
        if q:
            rows = c.execute("SELECT * FROM images WHERE caption LIKE ? OR path LIKE ? ORDER BY ts DESC LIMIT 100",
                             (f'%{q}%', f'%{q}%')).fetchall()
        else:
            rows = c.execute('SELECT * FROM images ORDER BY ts DESC LIMIT 100').fetchall()
        return [dict(r) for r in rows]

def lesson(kind, text):
    with db() as c:
        c.execute('INSERT INTO lessons(kind,text,ts) VALUES(?,?,?)', (kind, text[:500], time.time()))

def lessons(limit=30):
    with db() as c:
        return [dict(r) for r in c.execute('SELECT * FROM lessons ORDER BY ts DESC LIMIT ?',(int(limit),))]
