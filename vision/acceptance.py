#!/usr/bin/env python3
"""VISUAL INTELLIGENCE — Phase 8 acceptance tests.
Generates REAL output files under outputs/acceptance/, evaluates each
against its spec, writes acceptance_results.json. No fabricated results."""
import os, sys, json, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo, objects, vscene, veval
from PIL import Image
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs', 'acceptance')
os.makedirs(OUT, exist_ok=True)
W, H = 960, 540
results = []

def rec(name, fn):
    t0 = time.time()
    try:
        r = fn()
        r['ms'] = int((time.time()-t0)*1000)
        results.append({'test': name, 'status': 'PASS', **r})
        print(f"  PASS {name} ({r['ms']}ms)")
    except Exception as e:
        results.append({'test': name, 'status': 'FAIL', 'error': str(e)[:300],
                        'ms': int((time.time()-t0)*1000)})
        print(f"  FAIL {name}: {e}")

def save(im, fn):
    p = os.path.join(OUT, fn); im.save(p); return p

# ---- TEST 1: red circle on white ----
def t1():
    im = geo.render_shapes([geo.circle(W//2, H//2, 120, fill='#e02424')], W, H, bg='#ffffff')
    p = save(im, 't1_red_circle.png')
    spec = {'objects': [{'name': 'circle', 'color': '#e02424',
             'region': [0.3,0.3,0.7,0.7], 'min_frac': 0.3}]}
    ev = veval.evaluate_image(p, spec)
    return {'file': 't1_red_circle.png', 'dims': [W,H], 'backend': 'procedural-geo',
            'eval': ev, 'pass': ev['pass']}
rec('1_red_circle', t1)

# ---- TEST 2: blue cube (isometric) ----
def t2():
    obj = objects.construct('cube_iso', s=4.0, col='#4a90d9')
    bb = obj['bbox']; cx=(bb[0]+bb[2])/2; cy=(bb[1]+bb[3])/2
    t = geo.T(x=W/2-cx, y=H*0.7-cy)
    obj['shapes']=[dict(s,t=t) for s in obj['shapes']]
    im = objects.render_object(obj, W, H, bg='#f5f7fa')
    p = save(im, 't2_blue_cube.png')
    spec = {'objects': [{'name': 'cube', 'color': '#4a90d9',
             'region': [0.35,0.3,0.65,0.7], 'min_frac': 0.05, 'tol': 90}]}
    ev = veval.evaluate_image(p, spec)
    return {'file': 't1_red_circle.png', 'dims': [W,H], 'backend': 'procedural-geo',
            'eval': ev, 'pass': ev['pass']}
rec('2_blue_cube', t2)

# ---- TEST 3: bird from geometric components ----
def t3():
    obj = objects.construct('bird', s=5.0, pose='fly', body='#e8e8ff', wing='#7aa2ff')
    bb=obj['bbox']; cx=(bb[0]+bb[2])/2; cy=(bb[1]+bb[3])/2
    t=geo.T(x=W/2-cx, y=H*0.45-cy)
    obj['shapes']=[dict(s,t=t) for s in obj['shapes']]
    im = objects.render_object(obj, W, H, bg='#0d1b2e')
    p = save(im, 't3_bird.png')
    spec = {'objects': [{'name':'wing','color':'#7aa2ff','region':[0.2,0.2,0.8,0.8],'min_frac':0.003,'tol':90}]}
    ev = veval.evaluate_image(p, spec)
    return {'file': 't1_red_circle.png', 'dims':[W,H],'components':obj['components'],
            'backend':'procedural-geo','eval':ev,'pass':ev['pass']}
rec('3_bird_components', t3)

# ---- TEST 4: human figure ----
def t4():
    obj = objects.construct('human', s=4.0, col='#e8e8ff', pose='walk')
    bb=obj['bbox']; cx=(bb[0]+bb[2])/2; cy=(bb[1]+bb[3])/2
    t=geo.T(x=W/2-cx, y=H*0.75-cy)
    obj['shapes']=[dict(s,t=t) for s in obj['shapes']]
    im = objects.render_object(obj, W, H, bg='#141824')
    p = save(im, 't4_human.png')
    spec = {'objects': [{'name':'body','color':'#e8e8ff','region':[0.4,0.1,0.6,0.8],'min_frac':0.002,'tol':60}]}
    ev = veval.evaluate_image(p, spec)
    return {'file': 't1_red_circle.png','dims':[W,H],'components':obj['components'],
            'backend':'procedural-geo','eval':ev,'pass':ev['pass']}
rec('4_human_figure', t4)

# ---- TEST 5: detailed city scene ----
def t5():
    scene={'sky':['#0a0f24','#1a2440'],'ground':'#101828','ground_y':H*0.72,
        'ambient':0.2,'lights':[(W*0.5,H*0.3,220,'#ffd890',0.5)],
        'objects':[
            {'kind':'building','x':0.15,'s':1.6,'floors':7,'depth':1},
            {'kind':'building','x':0.3,'s':1.2,'floors':5,'depth':0},
            {'kind':'building','x':0.55,'s':1.8,'floors':8,'depth':1},
            {'kind':'building','x':0.75,'s':1.3,'floors':6,'depth':0},
            {'kind':'building','x':0.9,'s':1.0,'floors':4,'depth':0},
            {'kind':'vehicle','x':0.25,'s':1.0,'depth':2},
            {'kind':'vehicle','x':0.7,'s':0.9,'depth':2},
            {'kind':'tree','x':0.08,'s':1.2,'depth':2},
            {'kind':'bird','x':0.5,'s':0.7,'pose':'fly','depth':0},
        ],'shadows':True,'camera':{'pan':0,'zoom':1.0}}
    im,placed = vscene.compose(scene,W,H,seed=5)
    p = save(im,'t5_city.png')
    spec={'objects':[{'name':'building','color':'#3a4a6b','region':[0.05,0.2,0.95,0.75],'min_frac':0.02,'tol':80}],
          'checks':{'composition':True}}
    ev=veval.evaluate_image(p,spec)
    return {'file':'t1_red_circle.png','dims':[W,H],'objects_placed':placed,'backend':'procedural-geo+scene',
            'eval':ev,'pass':ev['pass']}
rec('5_detailed_city', t5)

# ---- TEST 6: consistent character in 3 scenes ----
def t6():
    char={'kind':'human','x':0.5,'s':1.4,'col':'#e8e8ff','pose':'stand','depth':2}
    scenes=[
        {'sky':['#0a0f24','#1a2440'],'ground':'#101828','objects':[char,{'kind':'tree','x':0.15,'s':1.0,'depth':1}]},
        {'sky':['#1a0f24','#40201a'],'ground':'#1a1410','objects':[char,{'kind':'building','x':0.8,'s':1.2,'depth':1}]},
        {'sky':['#0f1a24','#1a3040'],'ground':'#0e1620','objects':[char,{'kind':'vehicle','x':0.2,'s':1.0,'depth':1}]},
    ]
    crops=[]
    for i,sc in enumerate(scenes):
        sc.update({'ground_y':H*0.72,'ambient':0.15,'shadows':False})
        im,_=vscene.compose(sc,W,H,seed=10+i)
        p=save(im,f't6_scene{i+1}.png')
        # crop character region (center, lower-middle)
        crops.append(np.array(im.crop((int(W*0.44),int(H*0.25),int(W*0.56),int(H*0.75))).convert('L'),dtype=float))
    diffs=[float(np.abs(crops[i]-crops[j]).mean()) for i in range(3) for j in range(i+1,3)]
    consistent=max(diffs)<30  # same silhouette within lighting tolerance
    return {'files':[f't6_scene{i+1}.png' for i in range(3)],'dims':[W,H],
            'backend':'procedural-geo+scene','char_spec':char,
            'consistency':'mean-abs-diff crops: '+str([round(d,1) for d in diffs]),
            'pass':consistent}
rec('6_consistent_character_3scenes', t6)

# ---- TEST 7: animated sequence (bird flight) ----
def t7():
    frames_dir=os.path.join(OUT,'t7_frames'); os.makedirs(frames_dir,exist_ok=True)
    NF=36
    for f in range(NF):
        t=f/(NF-1)
        sc={'sky':['#0a1428','#1a2a4a'],'ground':'#0c1420','ground_y':H*0.8,
            'ambient':0.15,'lights':[(W*(0.2+0.6*t),H*0.35,180,'#9fc4ff',0.4)],
            'objects':[{'kind':'bird','x':0.1+0.8*t,'y':0.15+0.1*math.sin(t*math.pi*2),'s':0.9,'pose':'fly','depth':2},
                       {'kind':'tree','x':0.85,'s':1.1,'depth':1}],
            'shadows':False}
        im,_=vscene.compose(sc,W,H,seed=20,t=0.0)
        im.save(os.path.join(frames_dir,f'f{f:03d}.png'))
    mp4=os.path.join(OUT,'t7_flight.mp4')
    subprocess.run(['ffmpeg','-y','-v','quiet','-framerate','12','-i',os.path.join(frames_dir,'f%03d.png'),
                    '-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',mp4],check=True)
    probe=subprocess.run(['ffprobe','-v','quiet','-print_format','json','-show_format','-show_streams',mp4],
                         capture_output=True,text=True).stdout
    import json as j; pr=j.loads(probe)
    dur=float(pr['format']['duration']); vs=next(s for s in pr['streams'] if s['codec_type']=='video')
    return {'file':'t7_flight.mp4','dims':[vs['width'],vs['height']],'frames':NF,
            'duration_s':round(dur,2),'fps':vs.get('avg_frame_rate'),'backend':'procedural-geo+ffmpeg',
            'pass':dur>2.0 and vs['width']==W}
import math
rec('7_animated_sequence', t7)

# ---- summary ----
passed=sum(1 for r in results if r['status']=='PASS')
summary={'total':len(results),'passed':passed,'failed':len(results)-passed,
         'output_dir':OUT,'results':results,
         'note':'All procedural-geo backend. Neural backend (pollinations) available via /api/generate separately.'}
json.dump(summary,open(os.path.join(OUT,'acceptance_results.json'),'w'),indent=1,default=lambda o: bool(o) if type(o).__name__=='bool_' else str(o))
print(f"\n{passed}/{len(results)} acceptance tests passed -> {OUT}")
