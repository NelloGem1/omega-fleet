#!/usr/bin/env python3
"""VISUAL EVALUATION — compare rendered output against a visual spec.
Objective checks only: pixel colors, region occupancy, geometry.
Semantic identity ("is that really a bird?") is flagged HEURISTIC —
requires human review or a VLM; never claimed as verified."""
import json, os
import numpy as np
from PIL import Image

def _mask_color(a, target, tol=70):
    t=np.array(target)
    return (np.abs(a.astype(int)-t).sum(2) < tol*3)

def _region_frac(mask, x0,y0,x1,y1):
    H,W=mask.shape; x0=max(0,int(x0*W));x1=min(W,int(x1*W));y0=max(0,int(y0*H));y1=min(H,int(y1*H))
    reg=mask[y0:y1,x0:x1]
    return float(reg.mean()) if reg.size else 0.0

def evaluate_image(path, spec):
    """spec: {objects:[{name,color:'#rrggbb',region:[x0,y0,x1,y1],min_frac}],
             checks:{not_blank,composition}} -> eval dict"""
    im=np.array(Image.open(path).convert('RGB')).astype(int)
    H,W,_=im.shape
    checks={}; details={}
    # not blank
    std=float(im.reshape(-1,3).std())
    checks['not_blank']=std>8
    details['pixel_std']=round(std,1)
    # per-object color presence in expected region
    obj_results=[]
    for o in spec.get('objects',[]):
        col=o.get('color'); reg=o.get('region',[0.1,0.1,0.9,0.9]); mf=o.get('min_frac',0.005)
        if not col: continue
        from geo import hx
        m=_mask_color(im,hx(col),tol=o.get('tol',70))
        frac=_region_frac(m,*reg)
        ok=frac>=mf
        obj_results.append({'name':o.get('name','?'),'color':col,
                            'region_frac':round(frac,4),'min_frac':mf,'pass':ok})
    checks['objects_color_match']=all(r['pass'] for r in obj_results) if obj_results else None
    # composition: object pixels spread (not all in one corner)
    if spec.get('checks',{}).get('composition'):
        nonbg=(im.sum(2)<740)  # not near-white
        ys,xs=np.where(nonbg)
        if len(xs):
            cx,cy=xs.mean()/W,ys.mean()/H
            spread=xs.std()/W+ys.std()/H
            checks['composition_centered']=0.15<cx<0.85 and spread>0.05
            details['content_centroid']=[round(cx,2),round(cy,2)]
    unverifiable=['object_identity_semantic','style','aesthetic_quality']
    passed=[v for v in checks.values() if v is not None]
    return {'file':os.path.basename(path),'dims':[W,H],
            'checks':checks,'details':details,'objects':obj_results,
            'unverifiable':unverifiable,
            'pass':all(passed) if passed else False,
            'note':'pixel-level objective checks only; semantic identity requires review'}

# ---------- Module D: spatial/relational evaluation ----------
def _components(mask, stride=3):
    """count blobs on downsampled mask; returns (count, centroids_norm)"""
    H,W=mask.shape; seen=np.zeros_like(mask,bool); cents=[]
    for y in range(0,H,stride):
        for x in range(0,W,stride):
            if mask[y,x] and not seen[y,x]:
                stack=[(y,x)]; seen[y,x]=1; n=0; sx=sy=0
                while stack:
                    cy,cx=stack.pop(); n+=1; sx+=cx; sy+=cy
                    for dy,dx in((stride,0),(-stride,0),(0,stride),(0,-stride)):
                        ny,nx=cy+dy,cx+dx
                        if 0<=ny<H and 0<=nx<W and mask[ny,nx] and not seen[ny,nx]:
                            seen[ny,nx]=1; stack.append((ny,nx))
                if n>8: cents.append((sx/n/W, sy/n/H, n))
    return len(cents), cents

def _obj_mask(im, spec):
    from geo import hx
    return _mask_color(im, hx(spec['color']), tol=spec.get('tol',70))

def eval_spatial(path, spec):
    """spec: {objects:[{name,color,min_count?,max_count?}],
             relations:[{a:'name',b:'name',rel:'above|below|left_of|right_of|near'}]}
    Returns per-object presence/count/centroid + relation checks.
    Status: PASS | HUMAN_REVIEW | FAIL."""
    im=np.array(Image.open(path).convert('RGB')).astype(int)
    H,W,_=im.shape
    objs={}; review_needed=False; failures=[]
    for o in spec.get('objects',[]):
        m=_obj_mask(im,o)
        cnt,cents=_components(m)
        frac=float(m.mean())
        exp_min=o.get('min_count',1); exp_max=o.get('max_count',99)
        ok_count = exp_min<=cnt<=exp_max
        ok_frac = frac>=o.get('min_frac',0.0005)
        objs[o['name']]={'count':cnt,'frac':round(frac,4),
                         'centroid':cents[0][:2] if cents else None,
                         'count_ok':ok_count,'frac_ok':ok_frac}
        if not(ok_count and ok_frac): failures.append(o['name'])
        if cnt>1 and o.get('expect_single',True): review_needed=True
    # relations via centroids
    rel_results=[]
    for r in spec.get('relations',[]):
        A=objs.get(r['a'],{}).get('centroid'); B=objs.get(r['b'],{}).get('centroid')
        if not A or not B:
            rel_results.append({'rel':r,'pass':None,'note':'missing object centroid'}); continue
        dx,dy=B[0]-A[0],B[1]-A[1]  # normalized coords, y down
        # A rel B: dy/dx = B - A (y down). 'a above b' => A.y < B.y => dy > +thr
        rel=r['rel']; ok=None
        if rel=='above': ok=dy > 0.05
        elif rel=='below': ok=dy < -0.05
        elif rel=='left_of': ok=dx > 0.05
        elif rel=='right_of': ok=dx < -0.05
        elif rel=='near': ok=(dx*dx+dy*dy)**0.5 < 0.35
        rel_results.append({'a':r['a'],'b':r['b'],'rel':rel,'pass':ok,
                            'dx':round(dx,3),'dy':round(dy,3)})
        if ok is False: failures.append(f"relation:{r['a']} {rel} {r['b']}")
    rel_pass=[r['pass'] for r in rel_results if r['pass'] is not None]
    status='FAIL' if failures else ('HUMAN_REVIEW' if review_needed else 'PASS')
    return {'file':os.path.basename(path),'dims':[W,H],'objects':objs,
            'relations':rel_results,'failures':failures,
            'status':status,
            'note':'centroid/blob metrics are approximate; ambiguous counts -> HUMAN_REVIEW'}
