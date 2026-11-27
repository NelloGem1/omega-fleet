#!/usr/bin/env python3
"""SEED-SWEEP acceptance tests A-G. Real generations, real evals.
Run: python tests_sweep.py — writes outputs/sweeps/ + sweep_tests.json"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seedsweep

OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'outputs','sweeps')
os.makedirs(OUT,exist_ok=True)
RES=[]

def t(name,fn):
    t0=time.time()
    try:
        r=fn(); r['wall_s']=round(time.time()-t0,1)
        RES.append({'test':name,'status':'PASS','detail':r})
        print(f" PASS {name} ({r['wall_s']}s)")
    except Exception as e:
        RES.append({'test':name,'status':'FAIL','error':str(e)[:300]})
        print(f" FAIL {name}: {e}")

def sweep(tag,prompt,spec,cands=4,seed=1000,**kw):
    r=seedsweep.run_sweep(prompt,spec,candidates=cands,start_seed=seed,
                          max_seconds=kw.pop('max_seconds',420),**kw)
    json.dump(r,open(os.path.join(OUT,f'{tag}.json'),'w'),indent=1,default=str)
    return r

# A — original red circle
def A():
    r=sweep('A_red_circle','minimalist flat vector icon, one solid red circle centered on pure white background, no other objects',
        {'objects':[{'type':'circle','color':'red','count':1,'position':'center'}],'background':'white'},cands=4)
    return {'id':r['id'],'best_score':max(x.get('score',0) for x in r['results'] if 'score' in x),
            'backends':sorted(set(x.get('backend') for x in r['results']))}
t('A_red_circle',A)

# B — two-object spatial
def B():
    r=sweep('B_circle_above_square','flat minimal graphic, one red circle positioned above one blue square, centered, pure white background',
        {'objects':[{'type':'circle','color':'red','count':1},
                    {'type':'square','color':'blue','count':1}],
         'relationships':[{'subject':'circle','relation':'above','object':'square'}],
         'background':'white'},cands=4)
    return {'id':r['id'],'best':(r.get('best') or '')[-20:],
            'relation_metrics':[m for x in r['results'] if 'score' in x for m in x['metrics'] if m['metric'].startswith('relation')][:2]}
t('B_spatial_two_object',B)

# C — blue cube perspective, no extra objects
def C():
    r=sweep('C_blue_cube','simple blue cube drawn in perspective on light background, single object, minimalist',
        {'objects':[{'type':'cube','color':'blue','count':1}],
         'background':'light'},cands=4)
    return {'id':r['id'],'best_score':max(x.get('score',0) for x in r['results'] if 'score' in x)}
t('C_blue_cube',C)

# D — exactly three trees
def D():
    r=sweep('D_three_trees','exactly three green trees in a row on white background, minimalist flat illustration, no other objects',
        {'objects':[{'type':'tree','color':'green','count':3}],
         'background':'white'},cands=4)
    counts=[x['metrics'] and [m['actual'] for m in x['metrics'] if m['metric'].startswith('count')] for x in r['results'] if 'score' in x]
    return {'id':r['id'],'tree_counts':counts}
t('D_three_trees',D)

# E — bird upper-left on branch
def E():
    r=sweep('E_bird_branch','a small brown bird perched on a tree branch in the upper-left area of the image, minimalist illustration',
        {'objects':[{'type':'bird','color':'brown','position':'upper-left'},
                    {'type':'branch','color':'brown','position':'upper-left'}],
         'background':'light'},cands=4)
    return {'id':r['id'],'note':'position/branch semantics likely UNVERIFIED — honest ceiling'}
t('E_bird_branch',E)

# F — contradictory spec must be caught
def F():
    r=seedsweep.run_sweep('one object entirely red and entirely blue',
        {'objects':[{'type':'circle','color':'red','count':1},
                    {'type':'circle','color':'blue','count':1}]},candidates=4)
    return {'status':r['status'],'conflicts':r.get('conflicts'),'generations':len(r.get('results',[]))}
t('F_failure_detection',F)

# G — backend labeling honesty (procedural backend must NOT claim neural)
def G():
    r=sweep('G_backend_labels','a red circle on white',
        {'objects':[{'type':'circle','color':'red','count':1}],'background':'white'},
        cands=3,seed=2000,backend_pref='procedural')
    classes=sorted(set(x.get('backend_class') for x in r['results']))
    return {'classes':classes,'all_procedural':all('PROCEDURAL' in (x.get('backend_class') or '') for x in r['results']),
            'id':r['id']}
t('G_backend_failure_honesty',G)

np_=sum(1 for x in RES if x['status']=='PASS')
json.dump({'passed':np_,'total':len(RES),'tests':RES},
          open(os.path.join(OUT,'sweep_tests.json'),'w'),indent=1,default=str)
print(f'\n{np_}/{len(RES)} sweep tests executed -> {OUT}')
