#!/usr/bin/env python3
"""BENCH VERIFY — independent ground-truth validation (Phase 5).

Re-derives each object's mask ANALYTICALLY (point-in-shape tests on a pixel
grid) — completely separate code path from both the PIL generator and veval.
Compares derived bbox/centroid/area against the stored GT JSON.
Shared assumption disclosed: same analytic shape definitions (_verts) —
the geometry spec is the contract; this verifies rasterization fidelity.
"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from benchmark import point_in, analytic_bbox, OUT

def verify_gt(gt_path, sample=2):
    """sample=2 -> test every 2nd pixel (speed); bbox error bounded by sample."""
    gt=json.load(open(gt_path))
    W,H=gt['W'],gt['H']
    # z-order: later layer wins where shapes overlap
    order=sorted(gt['objects'],key=lambda o:o['layer'])
    results=[]
    for o in order:
        # rasterize THIS object alone analytically (occlusion handled separately)
        xs=[];ys=[]
        for y in range(0,H,sample):
            for x in range(0,W,sample):
                if point_in(o,x+0.5,y+0.5): xs.append(x);ys.append(y)
        if not xs:
            results.append({'id':o['id'],'ok':False,'error':'empty mask'});continue
        db=[min(xs),min(ys),max(xs)+sample,max(ys)+sample]
        dc=[sum(xs)/len(xs),sum(ys)/len(ys)]
        gb=o['bbox']; gc=o['centroid']
        # tolerance: sample step + rasterization
        tol=sample*2+2
        bok=all(abs(a-b)<=tol for a,b in zip(db,gb))
        cok=abs(dc[0]-gc[0])<=tol and abs(dc[1]-gc[1])<=tol
        # area ratio vs analytic approx
        est_area=len(xs)*sample*sample
        ab=analytic_bbox(o); aexp=(ab[2]-ab[0])*(ab[3]-ab[1])
        results.append({'id':o['id'],'ok':bok and cok,
            'bbox_der':db,'bbox_gt':gb,'centroid_der':[round(v,1) for v in dc],
            'centroid_gt':gc,'area_est':est_area,'bbox_area':round(aexp,1),
            'area_ratio':round(est_area/max(1,aexp),3)})
    return {'gt':gt['id'],'objects':results,
            'pass':all(r['ok'] for r in results)}

if __name__=='__main__':
    import glob
    n=ok=0
    for g in sorted(glob.glob(os.path.join(OUT,'*.gt.json'))):
        r=verify_gt(g);n+=1;ok+=r['pass']
        print(('PASS' if r['pass'] else 'FAIL'),r['gt'],
              f"objects={len(r['objects'])}")
        for o in r['objects']:
            if not o['ok']: print('   ',o)
    print(f'=== {ok}/{n} GT verified ===')
