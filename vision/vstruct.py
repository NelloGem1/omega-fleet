#!/usr/bin/env python3
"""VSTRUCT — Phase 9 structural intelligence layer.

Objects as hierarchical systems of connected components:
  - every component: cid, parent, geo shape(s), rel position, scale, rotation,
    explicit connections
  - relationships stored as data (attached_to/above/symmetrical_with/...)
  - pose = named bundle of component transforms
  - validation: missing parts, bad parents, broken links, bad transforms,
    sibling overlap, symmetry violations
  - flatten() composes the hierarchy into geo shapes for geo.render_shapes

Does NOT replace geo.py/objects.py/vscene.py/veval.py — it sits on top.
"""
import math, json, time
from geo import T, xf, hx, render_shapes

# ---------------- schema ----------------
# object = {
#   'name': str, 'kind': str,
#   'components': {cid: {'parent':cid|None,'pos':(x,y),'scale':s,'rot':deg,
#                        'shapes':[geo...],'hidden':bool}},
#   'order': [cid,...] draw order (parents before children),
#   'rels': [{'a':cid,'b':cid,'type':REL,'joint':str|None}],
#   'poses': {name:{cid:{'pos':..,'rot':..,'scale':..,'hidden':..}}},
#   'required': [cid,...] for missing-component checks
# }
RELS = ('attached_to','connected_to','above','below','inside','behind',
        'in_front_of','symmetrical_with','supports','rotates_around')

def comp(parent, pos, shapes, scale=1.0, rot=0.0, hidden=False):
    return {'parent':parent,'pos':list(pos),'scale':scale,'rot':rot,
            'shapes':shapes,'hidden':hidden}

def mkobj(name, components, order, rels, poses=None, required=None):
    return {'name':name,'components':components,'order':order,'rels':rels,
            'poses':poses or {},'required':required or list(components)}

def R(a,b,typ,joint=None): return {'a':a,'b':b,'type':typ,'joint':joint}

# ---------------- hierarchy math ----------------
def _chain(obj, cid):
    """cid -> list of ancestors root..self (cycle-safe)."""
    comps=obj['components']; out=[]; seen=set(); c=cid
    while c is not None and c not in seen and c in comps:
        seen.add(c); out.append(c); c=comps[c]['parent']
    return out[::-1]

def world_tf(obj, cid, pose=None, overrides=None):
    """compose pos/scale/rot up the parent chain -> geo transform dict.
    pose/overrides: {cid:{pos?,rot?,scale?,hidden?}} partial."""
    comps=obj['components']; pose=pose or {}; ov=overrides or {}
    px=py=sx=sy=rot=0.0
    # accumulate: child transform applies in parent's frame
    chain=_chain(obj,cid)
    M={'x':0.0,'y':0.0,'s':1.0,'r':0.0}
    def apply(M, dx,dy, ds, dr):
        # M_new = M_old ∘ T_node  (geo.xf order: rotate→scale→translate)
        a=math.radians(M['r']); c,sn=math.cos(a),math.sin(a)
        M['x'] += (dx*c-dy*sn)*M['s']; M['y']+=(dx*sn+dy*c)*M['s']
        M['s']*=ds; M['r']+=dr; return M
    for c in chain:
        cc=comps[c]
        st=(pose.get(c) or {}); st.update(ov.get(c) or {})
        pos=st.get('pos',cc['pos']); sc=st.get('scale',cc['scale']); rt=st.get('rot',cc['rot'])
        apply(M,pos[0],pos[1],sc,rt)
    return {'tx':M['x'],'ty':M['y'],'s':M['s'],'r':M['r']}

def is_hidden(obj,cid,pose=None,overrides=None):
    pose=pose or {}; ov=overrides or {}
    for c in _chain(obj,cid):
        cc=obj['components'][c]
        st=(pose.get(c) or {}); st.update(ov.get(c) or {})
        if st.get('hidden',cc['hidden']): return True
    return False

def flatten(obj, pose=None, overrides=None):
    """hierarchy -> flat geo shape list (renderable)."""
    out=[]
    for cid in obj['order']:
        if cid not in obj['components']: continue
        if is_hidden(obj,cid,pose,overrides): continue
        t=world_tf(obj,cid,pose,overrides)
        for s in obj['components'][cid]['shapes']:
            s2=dict(s); s2['t']=t; out.append(s2)
    return out

def _resolve_pose(obj,pose):
    if pose is None or isinstance(pose,dict): return pose
    return set_pose(obj,pose)

def render(obj,W=480,H=360,bg='#101828',pose=None,overrides=None):
    return render_shapes(flatten(obj,_resolve_pose(obj,pose),overrides),W,H,bg)

# ---------------- transforms / poses ----------------
def set_pose(obj,pose_name):
    """return overrides dict applying a named pose (does not mutate)."""
    poses=obj.get('poses',{})
    if pose_name not in poses: raise KeyError(f'no pose {pose_name!r}; have {sorted(poses)}')
    return {cid:dict(v) for cid,v in poses[pose_name].items()}

def xform(obj,cid,**kw):
    """overrides for one component: move(dx,dy)|pos(x,y), rot(deg), scale(f), hide(bool)."""
    cc=obj['components'][cid]; o={}
    if 'pos' in kw: o['pos']=list(kw['pos'])
    if 'move' in kw:
        dx,dy=kw['move']; o['pos']=[cc['pos'][0]+dx,cc['pos'][1]+dy]
    if 'rot' in kw: o['rot']=kw['rot']
    if 'scale' in kw: o['scale']=kw['scale']
    if 'hide' in kw: o['hidden']=bool(kw['hide'])
    if 'show' in kw: o['hidden']=not kw['show']
    return {cid:o}

def replace_component(obj,cid,shapes):
    """swap a component's geometry; structure/relations preserved."""
    o={'components':{k:dict(v) for k,v in obj['components'].items()},
       'order':list(obj['order']),'rels':list(obj['rels']),
       'poses':{p:{c:dict(v) for c,v in pv.items()} for p,pv in obj['poses'].items()},
       'required':list(obj['required']),'name':obj['name']}
    o['components'][cid]['shapes']=shapes
    return o

def bbox_of(obj,pose=None,overrides=None):
    xs=[];ys=[]
    for cid in obj['order']:
        if cid not in obj['components'] or is_hidden(obj,cid,pose,overrides): continue
        t=world_tf(obj,cid,pose,overrides); cc=obj['components'][cid]
        for s in cc['shapes']:
            pts=s.get('pts')
            if pts: p2=[xf(p,t) for p in pts]; xs+=[p[0] for p in p2]; ys+=[p[1] for p in p2]
            elif s['type']=='rect':
                x,y=xf((s['x'],s['y']),t); xs+=[x,x+s['w']*t['s']]; ys+=[y,y+s['h']*t['s']]
            elif s['type'] in('circle','ellipse'):
                x,y=xf((s['x'],s['y']),t); r=(s.get('rx',s.get('r',0)))*t['s']
                xs+=[x-r,x+r]; ys+=[y-r,y+r]
    return (min(xs),min(ys),max(xs),max(ys)) if xs else (0,0,0,0)

# ---------------- validation ----------------
def validate(obj, strict_overlap=False):
    """structural checks -> {'ok':bool,'errors':[...],'warnings':[...]}."""
    errs=[]; warns=[]; comps=obj['components']
    # missing required
    for r in obj.get('required',[]):
        if r not in comps: errs.append(f'missing_component:{r}')
    # parent refs + cycles
    for cid,cc in comps.items():
        p=cc.get('parent')
        if p is not None and p not in comps: errs.append(f'invalid_parent:{cid}->{p}')
        if cid in _chain(obj,cid) and len(_chain(obj,cid))!=len(set(_chain(obj,cid))):
            pass
        seen=set(); c=cid
        while c is not None:
            if c in seen: errs.append(f'parent_cycle:{cid}'); break
            seen.add(c); c=comps.get(c,{}).get('parent')
    # order covers all components
    for cid in comps:
        if cid not in obj['order']: errs.append(f'not_in_draw_order:{cid}')
    # rel targets exist + valid type
    for r in obj.get('rels',[]):
        if r['type'] not in RELS: errs.append(f'invalid_rel_type:{r["type"]}')
        for end in('a','b'):
            if r[end] not in comps: errs.append(f'rel_missing_component:{r[end]}')
    # transforms sane
    for cid,cc in comps.items():
        for k in('pos','scale','rot'):
            v=cc.get(k)
            if v is None: errs.append(f'missing_transform:{cid}.{k}'); continue
            if isinstance(v,(int,float)) and (isinstance(v,float) and (math.isnan(v) or math.isinf(v))):
                errs.append(f'invalid_transform:{cid}.{k}')
        if cc.get('scale',1)<=0: errs.append(f'nonpositive_scale:{cid}')
        p=cc.get('pos')
        if p is not None and (len(p)!=2 or any(isinstance(v,float) and math.isnan(v) for v in p)):
            errs.append(f'invalid_pos:{cid}')
    # symmetry violations: pairs declared symmetrical_with must have mirror pos
    for r in obj.get('rels',[]):
        if r['type']=='symmetrical_with':
            a,b=comps.get(r['a']),comps.get(r['b'])
            if a and b:
                ax,ay=a['pos']; bx,by=b['pos']
                # symmetric about parent's vertical axis: pos.x mirrored
                # check against declared joint axis stored on rel
                axis=r.get('joint')
                if axis is None:
                    warns.append(f'symmetry_axis_undeclared:{r["a"]}/{r["b"]}')
                else:
                    try:
                        axstr=str(axis); axv=float(axstr.split('=')[-1]); ax0=axstr[0].lower()
                    except (ValueError,IndexError): warns.append(f'symmetry_axis_bad:{axis}'); continue
                    # mirror partner across declared axis: 'x=v' mirrors x-coord, 'y=v' mirrors y-coord
                    if ax0=='x': ok=abs(bx-(2*axv-ax))<2.0 and abs(by-ay)<2.0
                    elif ax0=='y': ok=abs(bx-ax)<2.0 and abs(by-(2*axv-ay))<2.0
                    else: ok=None
                    if ok is False: errs.append(f'symmetry_violation:{r["a"]}/{r["b"]}')
    # sibling overlap (leaf pairs sharing parent) — heuristic bbox test
    if strict_overlap:
        boxes={}
        for cid in obj['order']:
            if cid not in comps or is_hidden(obj,cid): continue
            x0,y0,x1,y1=bbox_of({**obj,'order':[cid]})
            boxes[cid]=(x0,y0,x1,y1)
        by_par={}
        for cid,cc in comps.items():
            by_par.setdefault(cc.get('parent'),[]).append(cid)
        for par,kids in by_par.items():
            for i in range(len(kids)):
                for j in range(i+1,len(kids)):
                    a,b=boxes.get(kids[i]),boxes.get(kids[j])
                    if not a or not b: continue
                    ox=min(a[2],b[2])-max(a[0],b[0]); oy=min(a[3],b[3])-max(a[1],b[1])
                    if ox>0 and oy>0:
                        area=ox*oy; amin=(a[2]-a[0])*(a[3]-a[1])
                        if amin>0 and area/amin>0.6:
                            warns.append(f'sibling_overlap:{kids[i]}/{kids[j]}')
    return {'ok':not errs,'errors':errs,'warnings':warns,
            'components':len(comps),'rels':len(obj.get('rels',[]))}

# ---------------- library: hierarchical objects ----------------
def _sh_circle(x,y,r,**k): from geo import circle; return [circle(x,y,r,**k)]
def _sh_ellipse(x,y,rx,ry,**k): from geo import ellipse; return [ellipse(x,y,rx,ry,**k)]
def _sh_rect(x,y,w,h,**k): from geo import rect; return [rect(x,y,w,h,**k)]
def _sh_poly(pts,**k): from geo import poly; return [poly(pts,**k)]
def _sh_line(x1,y1,x2,y2,w=3,**k): from geo import line; return [line(x1,y1,x2,y2,outline=k.pop('outline','#888'),width=w,**k)]

def bird():
    """BIRD hierarchy — poses: stand/fly/land."""
    C={}
    C['body']=comp(None,(0,0),_sh_ellipse(0,0,14,9,fill='#e8e8ff'))
    C['head']=comp('body',(11,-6),_sh_circle(0,0,5,fill='#e8e8ff'))
    C['eye']=comp('head',(3,-1),_sh_circle(0,0,1.4,fill='#111'))
    C['beak']=comp('head',(6,1),_sh_poly([(0,-1),(7,1),(0,3)],fill='#f4a261'))
    C['wing_l']=comp('body',(-3,-5),_sh_poly([(-2,-2),(-18,-14),(-10,2)],fill='#7aa2ff'))
    C['wing_r']=comp('body',(-3,3),_sh_poly([(-2,2),(-18,10),(-10,-2)],fill='#9cb8ff'))
    C['tail']=comp('body',(-13,1),_sh_poly([(0,0),(-12,-4),(0,4)],fill='#c9d4ff'))
    C['leg_l']=comp('body',(-3,9),_sh_line(0,0,0,8,3,outline='#f4a261'))
    C['leg_r']=comp('body',(3,9),_sh_line(0,0,0,8,3,outline='#e4a050'))
    order=['body','head','eye','beak','wing_l','wing_r','tail','leg_l','leg_r']
    rels=[R('head','body','attached_to'),R('eye','head','attached_to'),R('beak','head','attached_to'),
          R('wing_l','body','attached_to','shoulder'),R('wing_r','body','attached_to','shoulder'),
          R('tail','body','attached_to'),R('leg_l','body','attached_to','hip'),R('leg_r','body','attached_to','hip'),
          R('wing_l','wing_r','symmetrical_with','y=-1'),R('leg_l','leg_r','symmetrical_with','x=0'),
          R('wing_l','body','rotates_around','shoulder'),R('wing_r','body','rotates_around','shoulder')]
    poses={
      'stand':{},
      'fly':{'wing_l':{'rot':-35},'wing_r':{'rot':35},'body':{'pos':[0,-4]}},
      'land':{'wing_l':{'rot':-15},'wing_r':{'rot':15},'body':{'pos':[0,0]},
              'leg_l':{'pos':[-3,9]},'leg_r':{'pos':[3,9]}}}
    return mkobj('bird',C,order,rels,poses)

def human():
    """HUMAN figure — poses: stand/walk/sit."""
    C={}
    C['head']=comp(None,(0,-46),_sh_circle(0,0,7,fill='#e8e8ff'))
    C['torso']=comp(None,(0,-27),_sh_rect(-6,-11,12,22,fill='#7aa2ff'))
    C['arm_l']=comp('torso',(-5,-9),_sh_line(0,0,-9,20,4,outline='#e8e8ff'))
    C['arm_r']=comp('torso',(5,-9),_sh_line(0,0,9,20,4,outline='#d8d8f0'))
    C['leg_l']=comp('torso',(-3,11),_sh_line(0,0,-1,18,4,outline='#5a6a8a'))
    C['leg_r']=comp('torso',(3,11),_sh_line(0,0,1,18,4,outline='#4a5a7a'))
    order=['head','torso','arm_l','arm_r','leg_l','leg_r']
    rels=[R('head','torso','above'),R('arm_l','torso','attached_to','shoulder'),
          R('arm_r','torso','attached_to','shoulder'),R('leg_l','torso','attached_to','hip'),
          R('leg_r','torso','attached_to','hip'),
          R('arm_l','arm_r','symmetrical_with','x=0'),R('leg_l','leg_r','symmetrical_with','x=0'),
          R('leg_l','leg_r','supports','ground'),R('arm_l','torso','rotates_around','shoulder'),R('arm_r','torso','rotates_around','shoulder')]
    poses={
      'stand':{},
      'walk':{'leg_l':{'rot':18},'leg_r':{'rot':-18},'arm_l':{'rot':-15},'arm_r':{'rot':15}},
      'sit':{'torso':{'pos':[0,-14]},'head':{'pos':[0,-33]},
             'leg_l':{'rot':-80},'leg_r':{'rot':-80},'arm_l':{'rot':25},'arm_r':{'rot':-25}}}
    return mkobj('human',C,order,rels,poses)

def vehicle():
    """VEHICLE — wheels rotate around axles; poses: parked/moving."""
    C={}
    C['body']=comp(None,(0,0),_sh_poly([(-20,0),(20,0),(14,-12),(-14,-12)],fill='#c0392b'))
    C['cabin']=comp('body',(0,-12),_sh_poly([(-8,0),(8,0),(5,-8),(-5,-8)],fill='#bfe3ff'))
    C['wheel_fl']=comp(None,(-10,-2),_sh_circle(0,0,4,fill='#222'))
    C['wheel_fr']=comp(None,(10,-2),_sh_circle(0,0,4,fill='#222'))
    C['axle']=comp(None,(0,-2),_sh_line(-12,0,12,0,2,outline='#666'))
    order=['body','cabin','axle','wheel_fl','wheel_fr']
    rels=[R('cabin','body','attached_to','roof'),R('wheel_fl','body','attached_to','axle'),
          R('wheel_fr','body','attached_to','axle'),R('wheel_fl','axle','rotates_around','axle'),
          R('wheel_fr','axle','rotates_around','axle'),R('wheel_fl','wheel_fr','symmetrical_with','x=0'),
          R('wheel_fl','body','supports','ground'),R('wheel_fr','body','supports','ground')]
    poses={'parked':{},'moving':{'wheel_fl':{'rot':45},'wheel_fr':{'rot':45}}}
    return mkobj('vehicle',C,order,rels,poses)

def gear():
    """GEAR — teeth ring + hub + axis; axis rotates, teeth connected."""
    C={}
    teeth=[]
    for i in range(8):
        a=2*math.pi*i/8
        teeth.append(_sh_rect(math.cos(a)*16-3,math.sin(a)*16-3,6,6,fill='#b8b8c8')[0])
    C['teeth']=comp(None,(0,0),teeth)
    C['hub']=comp(None,(0,0),_sh_circle(0,0,6,fill='#2a2a33'))
    C['axis']=comp('hub',(0,0),_sh_circle(0,0,2,fill='#ffd890'))
    C['rim']=comp(None,(0,0),_sh_circle(0,0,16,fill=None,outline='#8a8a9a',width=2))
    order=['rim','teeth','hub','axis']
    rels=[R('teeth','rim','connected_to','mesh'),R('hub','rim','attached_to','center'),
          R('axis','hub','attached_to'),R('axis','hub','rotates_around','center')]
    poses={'idle':{},'spin':{'axis':{'rot':90},'hub':{'rot':90},'teeth':{'rot':90},'rim':{'rot':90}}}
    return mkobj('gear',C,order,rels,poses)

def building():
    """BUILDING — floors/windows/door as structural layers."""
    C={}
    C['foundation']=comp(None,(0,0),_sh_rect(-16,0,32,6,fill='#3a3a44'))
    walls=_sh_rect(-14,-44,28,38,fill='#3a4a6b')
    C['walls']=comp('foundation',(0,-38),walls)
    floors=[]
    for f in range(1,4):
        floors.append(_sh_line(-12,-38+f*9.5,12,-38+f*9.5,1,outline='#22304d')[0])
    C['floors']=comp('walls',(0,0),floors)
    wins=[]
    for fy in range(3):
        for fx in(-6,4):
            wins.append(_sh_rect(fx,-36+fy*9.5,5,4,fill='#7fb3d5')[0])
    C['windows']=comp('walls',(0,0),wins)
    C['door']=comp('walls',(0,0),_sh_rect(-2,-10,4,10,fill='#2a1a10'))
    C['roof']=comp('walls',(0,0),_sh_poly([(-16,-38),(0,-46),(16,-38)],fill='#22304d'))
    order=['foundation','walls','floors','windows','door','roof']
    rels=[R('walls','foundation','attached_to'),R('floors','walls','inside'),
          R('windows','walls','inside'),R('door','walls','attached_to','base'),
          R('roof','walls','above'),R('foundation','walls','supports')]
    poses={'day':{},'night':{'windows':{'pos':[0,0]},'door':{'hidden':True}}}
    return mkobj('building',C,order,rels,poses)

LIB={'bird':bird,'human':human,'vehicle':vehicle,'gear':gear,'building':building}

def construct(kind):
    if kind not in LIB: raise ValueError(f'unknown kind {kind}; have {sorted(LIB)}')
    return LIB[kind]()
