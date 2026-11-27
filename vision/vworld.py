#!/usr/bin/env python3
"""VWORLD — Module 10: visual world model & scene-graph intelligence.

Sits ON TOP of geo/vstruct/vscene/veval — does not modify Modules 1-9.

A SceneGraph is a structured representation of a placed scene:
  - every object: unique oid, category, vstruct hierarchy, world bbox,
    centroid, orientation, depth, provenance, visibility
  - relationships: 14 types; geometric ones are INFERRED from bboxes with
    a confidence score; declared ones carry provenance='declared_spec'.
    Unknown relationships are simply absent — never invented.

WorldModel extends scene graphs across frames (temporal tracking):
  identity persistence by oid, centroid velocity, direction, appearance /
  disappearance, occlusion, scene-transition detection.

Honesty contract: geometric consistency != semantic recognition.
All statuses: EXECUTION_PASS | EVALUATION_PASS | EVALUATION_FAIL |
HUMAN_REVIEW | UNAVAILABLE.
"""
import math, time, copy
from geo import T, xf, hx, render_shapes, poly, rect, circle, ellipse, line
import vstruct

W_DEFAULT, H_DEFAULT = 960, 540

# ---------------------------------------------------------------- props
# Scene-level props as minimal vstruct objects (hierarchy preserved).
def _mk(name, comps, order, rels=None, poses=None):
    return vstruct.mkobj(name, comps, order, rels or [], poses or {})

def cube():
    C={'front':vstruct.comp(None,(0,0),[rect(-12,-12,24,24,fill='#c8a06a',outline='#7a5a30',width=1)]),
       'top':vstruct.comp(None,(0,-12),[poly([(-12,-12),(0,-20),(12,-20),(12,-12)],fill='#e0bc82',outline='#7a5a30')]),
       'side':vstruct.comp(None,(12,-12),[poly([(12,-12),(12,12),(24,4),(24,-16)],fill='#a87f4e',outline='#7a5a30')])}
    return _mk('cube',C,['top','front','side'],
        [vstruct.R('top','front','above'),vstruct.R('side','front','connected_to'),
         vstruct.R('top','side','connected_to')])

def table():
    C={'top':vstruct.comp(None,(0,0),[rect(-40,-6,80,8,fill='#8a5a30',outline='#5a3a1a')]),
       'leg_l':vstruct.comp(None,(-32,2),[rect(-3,0,6,60,fill='#6a4020')]),
       'leg_r':vstruct.comp(None,(32,2),[rect(-3,0,6,60,fill='#6a4020')])}
    return _mk('table',C,['top','leg_l','leg_r'],
        [vstruct.R('leg_l','top','attached_to'),vstruct.R('leg_r','top','attached_to'),
         vstruct.R('top','leg_l','supports'),vstruct.R('top','leg_r','supports')])

def branch():
    C={'trunk':vstruct.comp(None,(0,0),[rect(-6,-40,12,80,fill='#5a3a1a')]),
       'limb':vstruct.comp('trunk',(0,-20),[rect(-60,-4,120,8,fill='#6a4525')]),
       'twig':vstruct.comp('limb',(30,-2),[line(0,0,-18,-14,outline='#6a4525',width=3)])}
    return _mk('branch',C,['trunk','limb','twig'],
        [vstruct.R('limb','trunk','attached_to'),vstruct.R('twig','limb','attached_to'),
         vstruct.R('limb','trunk','supports')])

def road():
    C={'bed':vstruct.comp(None,(0,0),[rect(-480,-8,960,16,fill='#2a2a33')]),
       'line':vstruct.comp('bed',(0,-1),[rect(-460,-1,920,2,fill='#c8c8a0')])}
    return _mk('road',C,['bed','line'],
        [vstruct.R('line','bed','inside')])

def bicycle():
    C={'frame':vstruct.comp(None,(0,0),[poly([(-16,-2),(0,-14),(14,-12),(-8,-2),(-16,-2)],fill='#3a7ab8',outline='#1a4a78'),
                            line(-8,-2,-14,-12,outline='#888',width=3),line(14,-12,18,-16,outline='#888',width=3)]),
       'wheel_r':vstruct.comp(None,(16,-2),[circle(0,0,6,fill=None,outline='#222',width=2)]),
       'wheel_l':vstruct.comp(None,(-16,-2),[circle(0,0,6,fill=None,outline='#222',width=2)]),
       'seat':vstruct.comp('frame',(-6,-14),[rect(-4,-2,8,3,fill='#333')]),
       'bar':vstruct.comp('frame',(18,-16),[line(0,0,-4,-6,outline='#888',width=3)])}
    return _mk('bicycle',C,['frame','wheel_r','wheel_l','seat','bar'],
        [vstruct.R('wheel_r','frame','attached_to','axle'),vstruct.R('wheel_l','frame','attached_to','axle'),
         vstruct.R('seat','frame','attached_to'),vstruct.R('bar','frame','attached_to','fork'),
         vstruct.R('wheel_r','wheel_l','symmetrical_with','x=0'),
         vstruct.R('wheel_r','frame','rotates_around','axle'),vstruct.R('wheel_l','frame','rotates_around','axle')],
        poses={'parked':{},'rolling':{'wheel_r':{'rot':30},'wheel_l':{'rot':30}}})

VWORLD_LIB = dict(vstruct.LIB)
VWORLD_LIB.update({'cube':cube,'table':table,'branch':branch,'road':road,'bicycle':bicycle})

def construct(kind):
    if kind not in VWORLD_LIB: raise ValueError(f'unknown kind {kind}; have {sorted(VWORLD_LIB)}')
    return VWORLD_LIB[kind]()

# ---------------------------------------------------------------- placement
def _root_comps(obj):
    return [cid for cid,c in obj['components'].items() if c.get('parent') is None]

def _measure(obj, ov):
    return vstruct.bbox_of(obj, overrides=ov or {})

def _shift_ov(obj, ov, dx, dy):
    """add world-space translation (dx,dy) to every root comp's pos."""
    ov2 = {cid: dict(v) for cid, v in (ov or {}).items()}
    for cid in _root_comps(obj):
        base = dict(ov2.get(cid) or {})
        orig = obj['components'][cid]['pos']
        cur = base.get('pos', orig)
        base['pos'] = [cur[0] + dx, cur[1] + dy]
        ov2[cid] = base
    return ov2

def place(kind_or_obj, x, y, scale=1.0, rot=0.0, pose=None, anchor='bottom',
          oid=None, category=None, depth=1, provenance='constructed', extra_ov=None):
    """Place a vstruct object in world coords. anchor: 'bottom' (feet on y),
    'center', 'top'. scale/rot apply about object-space origin then the
    measured bbox is re-anchored (documented approximation for rot!=0).
    Returns scene-entry dict."""
    obj = kind_or_obj if isinstance(kind_or_obj, dict) else construct(kind_or_obj)
    ov = {}
    if scale != 1.0 or rot:
        for cid in _root_comps(obj):
            ov[cid] = {'scale': obj['components'][cid].get('scale', 1.0) * scale,
                       'rot': obj['components'][cid].get('rot', 0.0) + rot}
    if pose is not None:
        ov.update(vstruct.set_pose(obj, pose) if isinstance(pose, str) else dict(pose))
    if extra_ov: ov.update(extra_ov)
    b = _measure(obj, ov)
    if b == (0,0,0,0):
        b = _measure(obj, None); ov = {}
    cx = (b[0]+b[2])/2; bot = b[3]; top = b[1]
    if anchor == 'bottom':   tx, ty = x - cx, y - bot
    elif anchor == 'top':    tx, ty = x - cx, y - top
    else:                    tx, ty = x - cx, y - (b[1]+b[3])/2
    ov = _shift_ov(obj, ov, tx, ty)
    b2 = _measure(obj, ov)
    entry = {'oid': oid or obj['name'], 'kind': obj['name'], 'obj': obj, 'ov': ov,
             'bbox': b2, 'depth': depth, 'category': category or obj['name'],
             'provenance': provenance, 'pose': pose if isinstance(pose,str) else None,
             'visible': True}
    entry['centroid'] = ((b2[0]+b2[2])/2, (b2[1]+b2[3])/2)
    entry['orient'] = rot
    return entry

def comp_bbox(entry, cid):
    """world bbox of a single component (parents' transforms still apply)."""
    obj = dict(entry['obj']); obj['order'] = [cid]
    return vstruct.bbox_of(obj, overrides=entry['ov'])

# geometric consistency predicates for declared relations (component-aware)
def _rel_geom_check(sg, r):
    """evaluate a declared relation against measured bboxes.
    Returns {'consistent':bool|None,'metric':...} — None = not decidable."""
    A = sg.objects.get(r['a']); B = sg.objects.get(r['b'])
    if not A or not B: return {'consistent': None, 'metric': 'missing object'}
    ba = comp_bbox(A, r['a_comp']) if r.get('a_comp') else _bb(A)
    bb = comp_bbox(B, r['b_comp']) if r.get('b_comp') else _bb(B)
    ca, cb = _centroid(ba), _centroid(bb)
    dx, dy = cb[0]-ca[0], cb[1]-ca[1]
    typ = r['type']; m = {}
    if typ in ('above','below','left_of','right_of','near','overlaps','inside','contains','supported_by'):
        pass
    elif typ in ('attached_to','connected_to'):
        d = math.hypot(dx, dy)
        m = {'centroid_dist': round(d,1)}
        return {'consistent': d < 0.35*math.hypot(sg.W, sg.H), 'metric': m}
    elif typ in ('moving_toward','moving_away_from'):
        return {'consistent': None, 'metric': 'requires temporal model'}
    else:
        return {'consistent': None, 'metric': f'no geometric predicate for {typ}'}
    if typ == 'above':    ok = ca[1] < cb[1] - 4; m={'dy':round(dy,1)}
    elif typ == 'below':  ok = ca[1] > cb[1] + 4; m={'dy':round(dy,1)}
    elif typ == 'left_of':ok = ca[0] < cb[0] - 4; m={'dx':round(dx,1)}
    elif typ == 'right_of':ok = ca[0] > cb[0] + 4; m={'dx':round(dx,1)}
    elif typ == 'inside':
        ok = ba[0]>=bb[0]-2 and ba[1]>=bb[1]-2 and ba[2]<=bb[2]+2 and ba[3]<=bb[3]+2; m={'bbox':ba}
    elif typ == 'contains':
        ok = bb[0]>=ba[0]-2 and bb[1]>=ba[1]-2 and bb[2]<=ba[2]+2 and bb[3]<=ba[3]+2; m={'bbox':bb}
    elif typ == 'overlaps': ok = _inter(ba,bb) > 0; m={'inter':round(_inter(ba,bb),1)}
    elif typ == 'near':
        d = math.hypot(dx,dy)/math.hypot(sg.W,sg.H); ok = d < 0.22; m={'dist_norm':round(d,3)}
    elif typ == 'supported_by':
        xov = max(0.0,min(ba[2],bb[2])-max(ba[0],bb[0]))/max(1.0,min(ba[2]-ba[0],bb[2]-bb[0]))
        gap = abs(ba[3]-bb[1])
        ok = xov > 0.25 and gap < 12; m={'x_overlap':round(xov,2),'gap':round(gap,1)}
    return {'consistent': bool(ok), 'metric': m}

# ---------------------------------------------------------------- scene graph
GEOM_RELS = ('above','below','left_of','right_of','inside','contains',
             'overlaps','near','supported_by')
ALL_RELS = GEOM_RELS + ('attached_to','connected_to','moving_toward','moving_away_from')

def _bb(e): return e['bbox']
def _area(b): return max(0.0,(b[2]-b[0]))*max(0.0,(b[3]-b[1]))
def _inter(a,b):
    return max(0.0,min(a[2],b[2])-max(a[0],b[0]))*max(0.0,min(a[3],b[3])-max(a[1],b[1]))

def _centroid(b): return ((b[0]+b[2])/2,(b[1]+b[3])/2)

class SceneGraph:
    """Structured scene: objects + typed relationships + provenance."""
    def __init__(self, name='scene', W=W_DEFAULT, H=H_DEFAULT):
        self.name=name; self.W=W; self.H=H
        self.objects={}          # oid -> entry
        self.declared=[]         # [{'a','b','type','note','provenance'}]
        self.t=0.0
        self.meta={}

    def add(self, entry, rels=None):
        oid=entry['oid']
        if oid in self.objects: raise ValueError(f'duplicate oid {oid}')
        self.objects[oid]=entry
        for r in (rels or []):
            d={'a':r.get('a',oid) if 'a' not in r else r['a'],
               'b':r.get('b'),'type':r['type'],
               'note':r.get('note',''),'provenance':r.get('provenance','declared_spec')}
            for k in ('a_comp','b_comp'):           # preserve component hints
                if r.get(k): d[k]=r[k]
            self.declared.append(d)
        return self

    # ---- geometric inference ----
    def infer_rels(self):
        """bbox-derived relationships with confidence. Never invents:
        returns only relations with measurable geometric evidence."""
        out=[]; ids=[o for o in self.objects.values() if o.get('visible',True)]
        diag=math.hypot(self.W,self.H)
        for i,A in enumerate(ids):
            for B in ids[i+1:]:
                a,b=_bb(A),_bb(B); ca,cb=_centroid(a),_centroid(b)
                amin=min(_area(a),_area(b)); inter=_inter(a,b)
                ov=inter/amin if amin>0 else 0.0
                dx=cb[0]-ca[0]; dy=cb[1]-ca[1]   # y down
                # vertical relations (need real separation, not just touch)
                sep_y=min(abs(a[3]-b[1]),abs(b[3]-a[1]))
                if abs(dy)>0.06*self.H:
                    if dy>0 and a[3]<=b[1]+6:      # A entirely above B's top
                        out.append(self._rel(A['oid'],B['oid'],'above',min(1.0,abs(dy)/(0.3*self.H))))
                    elif dy<0 and b[3]<=a[1]+6:
                        out.append(self._rel(B['oid'],A['oid'],'above',min(1.0,abs(dy)/(0.3*self.H))))
                if abs(dx)>0.06*self.W:
                    if dx>0 and a[2]<=b[0]+6:
                        out.append(self._rel(A['oid'],B['oid'],'left_of',min(1.0,abs(dx)/(0.3*self.W))))
                    elif dx<0 and b[2]<=a[0]+6:
                        out.append(self._rel(B['oid'],A['oid'],'left_of',min(1.0,abs(dx)/(0.3*self.W))))
                # containment
                def inside(p,q,m=2): return p[0]>=q[0]-m and p[1]>=q[1]-m and p[2]<=q[2]+m and p[3]<=q[3]+m
                if inside(a,b): out.append(self._rel(A['oid'],B['oid'],'inside',0.9))
                if inside(b,a): out.append(self._rel(B['oid'],A['oid'],'inside',0.9))
                # overlap
                if ov>0.05:
                    out.append(self._rel(A['oid'],B['oid'],'overlaps',min(1.0,ov*3)))
                # supported_by: bottom within 8px of other's top + x-overlap (both directions)
                for (P, Q, pn, qn) in ((A, B, 'a', 'b'), (B, A, 'b', 'a')):
                    pb, qb = _bb(P), _bb(Q)
                    xov = max(0.0, min(pb[2],qb[2])-max(pb[0],qb[0]))/max(1.0, min(pb[2]-pb[0],qb[2]-qb[0]))
                    if xov > 0.3 and abs(pb[3]-qb[1]) < 8 and pb[3] > qb[1]-8:
                        out.append(self._rel(P['oid'], Q['oid'], 'supported_by', min(1.0, xov)))
                # near
                d=math.hypot(dx,dy)/diag
                if d<0.22: out.append(self._rel(A['oid'],B['oid'],'near',1.0-d/0.22))
        # contains = inverse of inside (derived, marked)
        for r in list(out):
            if r['type']=='inside':
                out.append({'a':r['b'],'b':r['a'],'type':'contains','confidence':r['confidence'],
                            'provenance':'inferred_bbox','derived_from':'inside'})
        return out

    @staticmethod
    def _rel(a,b,typ,conf):
        return {'a':a,'b':b,'type':typ,'confidence':round(conf,3),
                'provenance':'inferred_bbox'}

    def relations(self):
        """merged view: declared (authoritative, geom-checked when possible)
        + inferred (confidence-scored). Unknown stays absent."""
        dec=[]
        for r in self.declared:
            r2=dict(r,confidence=1.0,provenance=r.get('provenance','declared_spec'))
            r2['geom_check']=_rel_geom_check(self,r2)
            dec.append(r2)
        inf=self.infer_rels()
        # declared wins on (a,b,type) conflicts; inferred kept otherwise
        keys={(r['a'],r['b'],r['type']) for r in dec}
        merged=dec+[r for r in inf if (r['a'],r['b'],r['type']) not in keys]
        return sorted(merged,key=lambda r:(r['a'],r['b'],r['type']))

    # ---- occlusion (draw order = ascending depth; later = nearer) ----
    def occlusion(self):
        ids=sorted((o for o in self.objects.values() if o.get('visible',True)),
                   key=lambda o:o.get('depth',1))
        out=[]
        for i,A in enumerate(ids):
            for B in ids[i+1:]:   # B drawn later -> B nearer
                inter=_inter(_bb(A),_bb(B)); aa=_area(_bb(A))
                if aa>0 and inter/aa>0.15:
                    out.append({'occluder':B['oid'],'occluded':A['oid'],
                                'frac':round(inter/aa,3)})
        return out

    # ---- serialization ----
    def to_dict(self, full=False):
        objs={}
        for oid,e in self.objects.items():
            b=e['bbox']
            objs[oid]={'kind':e['kind'],'category':e['category'],'bbox':[round(v,1) for v in b],
                       'centroid':[round(v,1) for v in e['centroid']],
                       'depth':e['depth'],'pose':e.get('pose'),'visible':e.get('visible',True),
                       'provenance':e['provenance'],'components':len(e['obj']['components']),
                       'hierarchy_ok':vstruct.validate(e['obj'])['ok']}
            if full: objs[oid]['ov']=e['ov']
        return {'name':self.name,'W':self.W,'H':self.H,'t':self.t,'meta':self.meta,
                'objects':objs,'relations':self.relations(),'occlusion':self.occlusion(),
                'counts':{'objects':len(objs),'relations':len(self.relations())}}

    # ---- rendering ----
    def render(self, path=None, W=None, H=None):
        """flatten all objects' hierarchies into one image, depth-sorted."""
        from PIL import Image
        W=W or self.W; H=H or self.H
        shapes=[]
        for e in sorted(self.objects.values(), key=lambda o:o.get('depth',1)):
            if not e.get('visible',True): continue
            for s in vstruct.flatten(e['obj'], overrides=e['ov']):
                shapes.append(s)
        im=render_shapes(shapes,W,H,bg='#101828')
        if path: im.save(path)
        return im

# ---------------------------------------------------------------- temporal
def _track_key(e): return e['oid']

class WorldModel:
    """temporal world model: sequence of SceneGraphs with object tracks."""
    def __init__(self, dt=1.0):
        self.dt=dt; self.frames=[]   # list of SceneGraph
        self.tracks={}               # oid -> {positions:[(t,cx,cy)], first,last,vel}
        self.events=[]               # appearance/disappearance/transition

    def add_frame(self, sg, t=None):
        t=self.dt*len(self.frames) if t is None else t
        sg.t=t; self.frames.append(sg)
        prev=self.frames[-2].objects if len(self.frames)>1 else {}
        cur=sg.objects
        for oid,e in cur.items():
            tr=self.tracks.setdefault(oid,{'positions':[],'kind':e['kind']})
            tr['positions'].append((t,e['centroid'][0],e['centroid'][1]))
            tr['last']=t
            if oid not in prev: self.events.append({'t':t,'type':'appearance','oid':oid})
        for oid in prev:
            if oid not in cur: self.events.append({'t':t,'type':'disappearance','oid':oid})
        if len(self.frames)>1:
            # scene transition: mean centroid jump or object-set change
            moved=0;n=0
            for oid in set(prev)&set(cur):
                a,b=prev[oid]['centroid'],cur[oid]['centroid']
                moved+=math.hypot(b[0]-a[0],b[1]-a[1]); n+=1
            setchg=len(set(prev)^set(cur))
            self.events.append({'t':t,'type':'frame',
                'mean_disp':round(moved/max(1,n),1),'set_change':setchg})
        self._update_tracks()
        return sg

    def _update_tracks(self):
        for oid,tr in self.tracks.items():
            p=tr['positions']
            if len(p)>=2:
                (t0,x0,y0),(t1,x1,y1)=p[-2],p[-1]
                dt=max(1e-6,t1-t0)
                tr['velocity']=[round((x1-x0)/dt,2),round((y1-y0)/dt,2)]
                sp=math.hypot(tr['velocity'][0],tr['velocity'][1])
                tr['speed']=round(sp,2)
                if sp>0.5:
                    tr['direction']=[round(tr['velocity'][0]/sp,3),round(tr['velocity'][1]/sp,3)]
            tr['frames_seen']=len(p)

    def temporal_rels(self, frame_idx=-1):
        """moving_toward / moving_away_from between tracked objects."""
        if not self.frames: return []
        sg=self.frames[frame_idx]; out=[]
        vel={oid:tr.get('velocity') for oid,tr in self.tracks.items()
             if tr.get('velocity') and math.hypot(*tr['velocity'])>0.5}
        for oid,v in vel.items():
            e=sg.objects.get(oid)
            if not e: continue
            for oid2,e2 in sg.objects.items():
                if oid2==oid: continue
                d0=math.hypot(e['centroid'][0]-e2['centroid'][0],e['centroid'][1]-e2['centroid'][1])
                # predicted next position
                nx=e['centroid'][0]+v[0]*self.dt; ny=e['centroid'][1]+v[1]*self.dt
                d1=math.hypot(nx-e2['centroid'][0],ny-e2['centroid'][1])
                if d0-d1>2.0: out.append({'a':oid,'b':oid2,'type':'moving_toward',
                    'confidence':round(min(1.0,(d0-d1)/20),3),'provenance':'temporal_track'})
                elif d1-d0>2.0: out.append({'a':oid,'b':oid2,'type':'moving_away_from',
                    'confidence':round(min(1.0,(d1-d0)/20),3),'provenance':'temporal_track'})
        return out

    def transitions(self, thresh=25.0):
        """scene cuts: frames where mean displacement or set change is large."""
        out=[]
        for i in range(1,len(self.frames)):
            ev=[e for e in self.events if e.get('t')==self.frames[i].t and e['type']=='frame']
            if ev:
                e=ev[0]
                if e['mean_disp']>thresh or e['set_change']>1:
                    out.append({'between':[i-1,i],'t':self.frames[i].t,
                                'mean_disp':e['mean_disp'],'set_change':e['set_change'],
                                'kind':'cut' if e['set_change']>1 else 'whip'})
        return out

    def report(self):
        return {'frames':len(self.frames),'tracks':{k:{'kind':v['kind'],
                'frames':v['frames_seen'],'velocity':v.get('velocity'),
                'speed':v.get('speed'),'direction':v.get('direction')}
                for k,v in self.tracks.items()},
                'events':[e for e in self.events if e['type']!='frame'],
                'transitions':self.transitions()}

# ---------------------------------------------------------------- verification
STATUSES=('EXECUTION_PASS','EVALUATION_PASS','EVALUATION_FAIL','HUMAN_REVIEW','UNAVAILABLE')

def check(name, cond, detail='', status=None):
    """status auto: EXECUTION fail vs EVALUATION fail distinguished by caller."""
    return {'name':name,'pass':bool(cond),'detail':str(detail)[:200],
            'status':status or ('EVALUATION_PASS' if cond else 'EVALUATION_FAIL')}
