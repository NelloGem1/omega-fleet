#!/usr/bin/env python3
"""BENCHMARK — Phase 11 independent ground-truth generator.

Generates synthetic scenes with ANALYTICALLY KNOWN ground truth (object
types, counts, colors, bboxes, centroids, sizes, relations, occlusion).
Ground truth is computed from the spec, NOT from veval — the evaluator
never grades its own homework.

A second, independent implementation (bench_verify.py) re-derives masks
by analytic point-in-shape tests to validate the GT before scoring.
"""
import os, json, math, time, hashlib
from PIL import Image, ImageDraw
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'bench_out')

def _id(p): return p+'-'+hashlib.md5(f'{time.time()}{os.urandom(6).hex()}'.encode()).hexdigest()[:10]
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for ch in iter(lambda:f.read(1<<20),b''): h.update(ch)
    return h.hexdigest()

# ---------------- analytic shape model (shared by generator + verifier) --
# object spec: {id,type:'circle'|'rect'|'triangle'|'ellipse', color:'#rrggbb',
#   cx,cy (center, px), size (radius/half-width), h (rect/tri height),
#   rot (deg, rect/triangle), occlude_by:[ids] (drawn on top), alpha?}
def _verts(o):
    cx,cy=o['cx'],o['cy']; s=o.get('size',20); t=o['type']
    if t=='circle': return ('circle',cx,cy,s)
    if t=='ellipse': return ('ellipse',cx,cy,s,o.get('h',s))
    if t=='rect':
        w=s; h=o.get('h',s*2); a=math.radians(o.get('rot',0))
        pts=[]
        for dx,dy in((-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)):
            pts.append((cx+dx*math.cos(a)-dy*math.sin(a), cy+dx*math.sin(a)+dy*math.cos(a)))
        return ('poly',pts)
    if t=='triangle':
        s2=s; a=math.radians(o.get('rot',0)); pts=[]
        for dx,dy in((0,-s2),(s2*0.9,s2*0.7),(-s2*0.9,s2*0.7)):
            pts.append((cx+dx*math.cos(a)-dy*math.sin(a), cy+dx*math.sin(a)+dy*math.cos(a)))
        return ('poly',pts)
    raise ValueError(t)

def analytic_bbox(o):
    """exact bbox from geometry (not rasterized)."""
    v=_verts(o)
    if v[0]=='circle': _,x,y,r=v; return (x-r,y-r,x+r,y+r)
    if v[0]=='ellipse': _,x,y,rx,ry=v; return (x-rx,y-ry,x+rx,y+ry)
    xs=[p[0] for p in v[1]]; ys=[p[1] for p in v[1]]
    return (min(xs),min(ys),max(xs),max(ys))

def point_in(o,px,py):
    """analytic membership — used by bench_verify (independent of PIL)."""
    v=_verts(o)
    if v[0]=='circle': _,x,y,r=v; return (px-x)**2+(py-y)**2<=r*r
    if v[0]=='ellipse': _,x,y,rx,ry=v; return ((px-x)/rx)**2+((py-y)/ry)**2<=1
    # ray casting for poly
    pts=v[1]; inside=False; n=len(pts); j=n-1
    for i in range(n):
        xi,yi=pts[i]; xj,yj=pts[j]
        if ((yi>py)!=(yj>py)) and (px<(xj-xi)*(py-yi)/(yj-yi)+xi): inside=not inside
        j=i
    return inside

# ---------------- scene generation ----------------
def generate_scene(spec, W=480, H=360):
    """spec: {id?, bg:'#hex', objects:[...], relations?:[{a,b,rel}]}
    Returns (png_path, gt_dict). Objects sorted: occluded first, occluders last
    (later draw = on top), unless spec order given via 'layer'."""
    sid=spec.get('id') or _id('scene')
    os.makedirs(OUT,exist_ok=True)
    png=os.path.join(OUT,f'{sid}.png')
    im=Image.new('RGB',(W,H),spec.get('bg','#f4f1ea'))
    d=ImageDraw.Draw(im)
    gt_objs=[]
    order=sorted(spec['objects'],key=lambda o:o.get('layer',0))
    for o in order:
        v=_verts(o); col=o['color']
        if v[0]=='circle': _,x,y,r=v; d.ellipse([x-r,y-r,x+r,y+r],fill=col)
        elif v[0]=='ellipse': _,x,y,rx,ry=v; d.ellipse([x-rx,y-ry,x+rx,y+ry],fill=col)
        else: d.polygon(v[1],fill=col)
        b=analytic_bbox(o)
        # clip bbox to image bounds (objects may extend off-frame)
        b=[max(0.0,b[0]),max(0.0,b[1]),min(float(W),b[2]),min(float(H),b[3])]
        clipped = b != list(analytic_bbox(o))
        # TRUE centroid of the VISIBLE region: analytic point-in-shape sampling
        v=_verts(o); sx=sy=n=0
        for yy in range(0,H,2):
            for xx in range(0,W,2):
                if point_in(o,xx+0.5,yy+0.5): sx+=xx;sy+=yy;n+=1
        cen=[sx/n,sy/n] if n else [o['cx'],o['cy']]
        # geometric centroid (may differ for clipped shapes)
        if v[0]=='poly': gcen=[sum(p[0] for p in v[1])/len(v[1]),sum(p[1] for p in v[1])/len(v[1])]
        else: gcen=[v[1],v[2]]
        gt_objs.append({'id':o['id'],'type':o['type'],'color':col,
            'cx':round(o['cx'],2),'cy':round(o['cy'],2),
            'size':o.get('size'),'h':o.get('h'),'rot':o.get('rot',0),
            'bbox':[round(v2,2) for v2 in b],'clipped':clipped,
            'centroid':[round(cen[0],2),round(cen[1],2)],
            'shape_centroid':[round(gcen[0],2),round(gcen[1],2)],
            'layer':o.get('layer',0)})
    im.save(png)
    # occlusion: object A occluded_by B if B layer> A layer and bboxes intersect >20% of A
    for a in gt_objs:
        a['occluded_by']=[]
        for b in gt_objs:
            if a is b or b['layer']<=a['layer']: continue
            ix=max(0,min(a['bbox'][2],b['bbox'][2])-max(a['bbox'][0],b['bbox'][0]))
            iy=max(0,min(a['bbox'][3],b['bbox'][3])-max(a['bbox'][1],b['bbox'][1]))
            aa=max(1,(a['bbox'][2]-a['bbox'][0])*(a['bbox'][3]-a['bbox'][1]))
            if ix*iy/aa>0.2: a['occluded_by'].append(b['id'])
    gt={'id':sid,'png':os.path.basename(png),'W':W,'H':H,'bg':spec.get('bg','#f4f1ea'),
        'objects':gt_objs,'relations':spec.get('relations',[]),
        'spec':{k:v for k,v in spec.items() if k!='objects'}|{'n_objects':len(spec['objects'])},
        'generator':'benchmark.py analytic shapes','ts':time.time()}
    gtp=os.path.join(OUT,f'{sid}.gt.json')
    json.dump(gt,open(gtp,'w'),indent=1)
    return png,gt

# ---------------- benchmark groups (Phase 4) ----------------
C={'red':'#d42a2a','blue':'#2a5fd4','green':'#2a9d4a','yellow':'#e0b92a',
   'purple':'#8a3ad4','orange':'#e07a2a','teal':'#2ab8b0','pink':'#d44a8a',
   'gray':'#777','brown':'#8a5a2a','navy':'#1a3a7a','beige':'#d9c8a8'}

def group_scenes():
    """10 difficulty groups -> list of (group, spec)."""
    S=[]
    # 1 separate objects
    S.append(('separate',{'bg':'#f4f1ea','objects':[
        {'id':'r1','type':'circle','color':C['red'],'cx':100,'cy':90,'size':30},
        {'id':'b1','type':'rect','color':C['blue'],'cx':300,'cy':120,'size':35,'h':50},
        {'id':'g1','type':'triangle','color':C['green'],'cx':200,'cy':260,'size':35}]}))
    # 2 overlapping objects (different colors)
    S.append(('overlap',{'bg':'#f4f1ea','objects':[
        {'id':'r1','type':'circle','color':C['red'],'cx':160,'cy':140,'size':45},
        {'id':'b1','type':'circle','color':C['blue'],'cx':210,'cy':150,'size':45,'layer':1},
        {'id':'g1','type':'rect','color':C['green'],'cx':300,'cy':240,'size':40,'h':60}]}))
    # 3 similar colors (within veval tol=70 -> will merge/confuse)
    S.append(('similar_colors',{'bg':'#f4f1ea','objects':[
        {'id':'r1','type':'circle','color':'#d42a2a','cx':120,'cy':120,'size':35},
        {'id':'r2','type':'circle','color':'#c23a3a','cx':240,'cy':120,'size':35},
        {'id':'r3','type':'circle','color':'#e03a3a','cx':360,'cy':120,'size':35}]}))
    # 4 shadows (dark offset blob under each object)
    S.append(('shadows',{'bg':'#f4f1ea','objects':[
        {'id':'sh1','type':'ellipse','color':'#555555','cx':140,'cy':270,'size':55,'h':12},
        {'id':'r1','type':'circle','color':C['red'],'cx':140,'cy':180,'size':35},
        {'id':'sh2','type':'ellipse','color':'#555555','cx':340,'cy':270,'size':55,'h':12},
        {'id':'b1','type':'rect','color':C['blue'],'cx':340,'cy':190,'size':35,'h':55}]}))
    # 5 partial occlusion
    S.append(('partial_occlusion',{'bg':'#f4f1ea','objects':[
        {'id':'r1','type':'circle','color':C['red'],'cx':150,'cy':160,'size':50},
        {'id':'b1','type':'rect','color':C['blue'],'cx':185,'cy':160,'size':40,'h':90,'layer':1},
        {'id':'g1','type':'circle','color':C['green'],'cx':360,'cy':260,'size':40}]}))
    # 6 different sizes same color
    S.append(('sizes',{'bg':'#f4f1ea','objects':[
        {'id':'s1','type':'circle','color':C['purple'],'cx':100,'cy':100,'size':15},
        {'id':'s2','type':'circle','color':C['purple'],'cx':240,'cy':140,'size':45},
        {'id':'s3','type':'circle','color':C['purple'],'cx':380,'cy':240,'size':70}]}))
    # 7 boundary touching
    S.append(('boundary',{'bg':'#f4f1ea','objects':[
        {'id':'e1','type':'circle','color':C['teal'],'cx':10,'cy':10,'size':20},
        {'id':'e2','type':'rect','color':C['orange'],'cx':470,'cy':350,'size':30,'h':40},
        {'id':'e3','type':'circle','color':C['pink'],'cx':480,'cy':180,'size':25},
        {'id':'e4','type':'triangle','color':C['navy'],'cx':240,'cy':0,'size':30}]}))
    # 8 multiple same type+color
    S.append(('same_type_multi',{'bg':'#f4f1ea','objects':[
        {'id':'m1','type':'circle','color':C['red'],'cx':80,'cy':90,'size':25},
        {'id':'m2','type':'circle','color':C['red'],'cx':200,'cy':130,'size':25},
        {'id':'m3','type':'circle','color':C['red'],'cx':330,'cy':100,'size':25},
        {'id':'m4','type':'circle','color':C['red'],'cx':410,'cy':200,'size':25}]}))
    # 9 ambiguous shapes (ellipse vs circle, rotated rect)
    S.append(('ambiguous_shapes',{'bg':'#f4f1ea','objects':[
        {'id':'a1','type':'ellipse','color':C['brown'],'cx':120,'cy':140,'size':40,'h':20},
        {'id':'a2','type':'ellipse','color':C['teal'],'cx':260,'cy':140,'size':20,'h':40},
        {'id':'a3','type':'rect','color':C['gray'],'cx':380,'cy':140,'size':30,'h':60,'rot':45}]}))
    # 10 contradictory spec: GT says 3 red circles, eval spec will claim 2
    S.append(('contradictory',{'bg':'#f4f1ea','objects':[
        {'id':'c1','type':'circle','color':C['red'],'cx':100,'cy':120,'size':30},
        {'id':'c2','type':'circle','color':C['red'],'cx':240,'cy':120,'size':30},
        {'id':'c3','type':'circle','color':C['red'],'cx':380,'cy':120,'size':30}],
        # eval spec uses HEX + min/max_count (veval ignores 'count' key;
        # named colors silently mask the background — benchmark finding #1)
        'eval_override':{'objects':[{'name':'red_thing','color':'#d42a2a',
                                     'min_count':2,'max_count':2}]}}))
    return S

# ---------------- prediction extraction (benchmark-side, NOT veval) -----
def hx2rgb(col):
    col=col.lstrip('#')
    if len(col)==3: col=''.join(c*2 for c in col)
    return tuple(int(col[i:i+2],16) for i in (0,2,4))

def predict(img_path, gt, color_tol=50):
    """Extract predicted objects: color mask -> connected components ->
    bbox/centroid/mean-color. Independent implementation from veval._components
    (flood fill, 4-conn, different bookkeeping)."""
    im=np.array(Image.open(img_path).convert('RGB')).astype(int)
    H,W,_=im.shape
    preds=[]
    # group GT objects by color -> mask per distinct color
    colors={}
    for o in gt['objects']: colors.setdefault(o['color'],[]).append(o)
    for col,objs in colors.items():
        t=np.array(hx2rgb(col))
        mask=(np.abs(im-t).sum(2)<color_tol*3)
        seen=np.zeros_like(mask,bool); blobs=[]
        for y in range(H):
            for x in range(W):
                if mask[y,x] and not seen[y,x]:
                    stack=[(y,x)];seen[y,x]=1;pts=[]
                    while stack:
                        cy,cx=stack.pop();pts.append((cy,cx))
                        for dy,dx in((1,0),(-1,0),(0,1),(0,-1)):
                            ny,nx=cy+dy,cx+dx
                            if 0<=ny<H and 0<=nx<W and mask[ny,nx] and not seen[ny,nx]:
                                seen[ny,nx]=1;stack.append((ny,nx))
                    if len(pts)>=40:
                        ys=[p[0] for p in pts];xs=[p[1] for p in pts]
                        blobs.append({'pts':len(pts),
                            'bbox':[min(xs),min(ys),max(xs)+1,max(ys)+1],
                            'centroid':[sum(xs)/len(xs),sum(ys)/len(ys)],
                            'mean_color':[round(float(im[ys[len(ys)//2],xs[len(xs)//2]][c]),1) for c in range(3)]})
        preds.append({'color':col,'expected_count':len(objs),'blobs':blobs})
    return preds

def iou(a,b):
    ix=max(0,min(a[2],b[2])-max(a[0],b[0]));iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    inter=ix*iy; uni=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter
    return inter/uni if uni>0 else 0
