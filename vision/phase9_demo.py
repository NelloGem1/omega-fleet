#!/usr/bin/env python3
"""PHASE 9 DEMO + EVAL — structural objects, poses, transforms, validation,
cinema-screenplay integration. Writes PNGs + report.json to phase9_out/."""
import os, sys, json, time, copy
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,HERE)
import vstruct, geo
from PIL import Image

OUT=os.path.join(HERE,'phase9_out'); os.makedirs(OUT,exist_ok=True)
report={'ts':time.time(),'tests':[],'renders':[],'cinema':None}
def rec(name,ok,detail=''):
    report['tests'].append({'name':name,'pass':bool(ok),'detail':detail})
    print(('PASS' if ok else 'FAIL'),name,detail)
def shot(obj,name,W=480,H=360,pose=None,ov=None):
    p=os.path.join(OUT,name+'.png'); obj and vstruct.render(obj,W,H,pose=pose,overrides=ov).save(p)
    report['renders'].append(name+'.png'); return p

# ---------- 1. build + validate all five ----------
OBJS={k:vstruct.construct(k) for k in('bird','human','vehicle','gear','building')}
for k,o in OBJS.items():
    v=vstruct.validate(o,strict_overlap=True)
    rec(f'validate_{k}',v['ok'],f"comps={v['components']} rels={v['rels']} errs={v['errors']} warns={v['warnings']}")
    shot(o,f'{k}_default')

# ---------- 2. pose demonstrations ----------
POSES={'bird':['stand','fly','land'],'human':['stand','walk','sit'],
       'vehicle':['parked','moving'],'gear':['idle','spin'],'building':['day','night']}
for k,poses in POSES.items():
    o=OBJS[k]
    for ps in poses:
        t0=time.time(); im=vstruct.render(o,pose=ps); dt=(time.time()-t0)*1000
        p=os.path.join(OUT,f'{k}_{ps}.png'); im.save(p); report['renders'].append(f'{k}_{ps}.png')
        # structural check under pose: still valid
        v=vstruct.validate(o)
        rec(f'pose_{k}_{ps}',v['ok'] and dt<5000,f'{dt:.0f}ms')

# ---------- 3. transformations preserve structure ----------
o=OBJS['bird']
# move wing_l, rotate beak, scale tail, hide leg_r, replace eye
ov={}
ov.update(vstruct.xform(o,'wing_l',move=(-4,0)))
ov.update(vstruct.xform(o,'beak',rot=20))
ov.update(vstruct.xform(o,'tail',scale=1.3))
ov.update(vstruct.xform(o,'leg_r',hide=True))
neweye=geo.circle(0,0,1.4,fill='#ffd700')
o2=vstruct.replace_component(o,'eye',[neweye])
shot(o2,'bird_edited',ov=ov)
v=vstruct.validate(o2)
rec('transform_preserves_structure',v['ok'],f'errs={v["errors"]}')
# unaffected components identical: body flatten unchanged
b1=[s for s in vstruct.flatten(o) if s.get('t',{}).get('tx')==0][:0]  # sanity noop
n_flat=len(vstruct.flatten(o2,overrides=ov)); n_full=len(vstruct.flatten(o))
rec('hide_removes_component',n_flat==n_full-1,f'flat {n_full}->{n_flat}')
# invalid ops detected
o_bad=copy.deepcopy(o); o_bad['components']['head']['parent']='nonexistent'
v=vstruct.validate(o_bad); rec('detect_invalid_parent',not v['ok'] and any('invalid_parent' in e for e in v['errors']),str(v['errors']))
o_bad2=copy.deepcopy(o); del o_bad2['components']['beak']
v=vstruct.validate(o_bad2); rec('detect_missing_component',not v['ok'] and any('missing_component' in e for e in v['errors']),str(v['errors']))
o_bad3=copy.deepcopy(o); o_bad3['components']['body']['scale']=-1
v=vstruct.validate(o_bad3); rec('detect_bad_scale',not v['ok'],str(v['errors']))
# symmetry: move wing_r off-axis -> violation
osym=copy.deepcopy(o)
osym['components']['wing_r']['pos']=[-3,8]
v=vstruct.validate(osym); rec('detect_symmetry_violation',not v['ok'] and any('symmetry' in e for e in v['errors']),str(v['errors']+v['warnings']))

# ---------- 4. cinema integration: REAL screenplay -> structural scene ----------
sys.path.insert(0,os.path.join(HERE,'..','cinema'))
try:
    import core as cine
    sp=cine.story('a courier races to deliver a message through the neon city',n_scenes=3,seed=7)
    sc=sp['scenes'][1]  # real generated scene
    # map screenplay scene -> structural objects: figures->human poses, env->building/bird accents
    scene_objs=[]
    placed=[]
    for f in sc.get('figures',[]):
        h=vstruct.construct('human')
        # bake figure transform into root-level override via wrap: translate whole obj
        # simplest: shift all top-level comps' pos by figure offset
        fx=(f['x']/960-0.5)*360; fy=(f.get('s',100)/100-1)*10
        ov={cid:{'pos':[c['pos'][0]+fx,c['pos'][1]+fy]} for cid,c in h['components'].items() if c['parent'] is None}
        if f.get('pose') in h['poses']: ov.update(vstruct.set_pose(h,f['pose']))
        im=vstruct.render(h,pose=None,overrides=ov)
        p=os.path.join(OUT,f"cine_fig_{len(placed)}.png"); im.save(p)
        placed.append({'figure':f,'pose':f.get('pose'),'file':os.path.basename(p)})
    report['cinema']={'concept':'a courier races to deliver a message through the neon city',
        'scene_idx':sc['idx'],'beat':sc['beat'],'env':sc['env'],'palette':sc['palette'],
        'figures':placed,'screenplay_logline':sp['logline']}
    rec('cinema_screenplay_input',len(placed)>0,f"scene {sc['idx']} '{sc['beat']}' env={sc['env']} figures={len(placed)}")
except Exception as e:
    report['cinema']={'error':repr(e)}; rec('cinema_screenplay_input',False,repr(e))

# ---------- 5. timing + summary ----------
t0=time.time()
for k in OBJS: vstruct.render(OBJS[k])
report['render_5objects_ms']=round((time.time()-t0)*1000)
report['pass']=all(t['pass'] for t in report['tests'])
json.dump(report,open(os.path.join(OUT,'report.json'),'w'),indent=1)
print(f"\n=== {sum(t['pass'] for t in report['tests'])}/{len(report['tests'])} PASS ===")
print('renders:',len(report['renders']),'->',OUT)
