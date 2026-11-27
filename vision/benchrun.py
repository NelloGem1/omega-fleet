#!/usr/bin/env python3
"""BENCH RUN — Phase 11 scoring + archive.
For each benchmark scene: generate -> verify GT (bench_verify) -> predict
(benchmark.predict) -> veval.eval_spatial (evaluator under test) -> metrics
-> append-only archive with SHA-256 + versions."""
import os, sys, json, time, hashlib, glob
import numpy as np
from PIL import Image
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,HERE)
import benchmark as B, bench_verify, veval

ARCH=os.path.join(HERE,'bench_archive'); os.makedirs(ARCH,exist_ok=True)
IDX=os.path.join(ARCH,'index.jsonl')
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for ch in iter(lambda:f.read(1<<20),b''): h.update(ch)
    return h.hexdigest()

def eval_spec_from_gt(gt, override=None):
    """build veval.eval_spatial spec from GT.
    IMPORTANT: colors passed as HEX — veval.geo.hx() cannot parse color NAMES
    ('red' -> default grey -> mask matches background -> vacuous PASS).
    The benchmark caught this evaluator bug; names kept only in 'name'."""
    if override: return override
    from collections import Counter
    cnt=Counter((o['color'],o['type']) for o in gt['objects'])
    objs=[]
    for (col,typ),n in cnt.items():
        objs.append({'name':f'{color_name(col)}_{typ}','color':col,
                     'min_count':n,'max_count':n,'expect_single':n==1})
    return {'objects':objs,'relations':list(gt.get('relations',[]))}

def color_name(hexcol):
    m={'#d42a2a':'red','#c23a3a':'red','#e03a3a':'red','#2a5fd4':'blue','#2a9d4a':'green',
       '#e0b92a':'yellow','#8a3ad4':'purple','#e07a2a':'orange','#2ab8b0':'teal',
       '#d44a8a':'pink','#777':'gray','#555':'gray','#8a5a2a':'brown','#1a3a7a':'navy',
       '#d9c8a8':'beige','#f4f1ea':'bg'}
    return m.get(hexcol,hexcol)

def score_scene(png, gt, group):
    """returns metrics dict: detection P/R/F1, count acc, bbox IoU, color acc,
    relation acc (via veval), FPR/FNR."""
    preds=B.predict(png,gt)
    # flatten predicted blobs with their color group
    pblobs=[]
    for pg in preds:
        for b in pg['blobs']: pblobs.append({**b,'color':pg['color']})
    # match GT objects to predicted blobs: same color, best centroid distance
    tp=fp=fn=0; ious=[]; cdists=[]; col_ok=0; col_n=0
    used=set()
    for o in gt['objects']:
        cands=[(i,b) for i,b in enumerate(pblobs)
               if i not in used and b['color']==o['color']]
        if not cands:
            fn+=1; continue
        # choose nearest centroid
        oc=[(o['centroid'][0],o['centroid'][1])]
        i,b=min(cands,key=lambda ib:((ib[1]['centroid'][0]-oc[0][0])**2+
                                     (ib[1]['centroid'][1]-oc[0][1])**2)**0.5)
        d=((b['centroid'][0]-oc[0][0])**2+(b['centroid'][1]-oc[0][1])**2)**0.5
        ov=B.iou(b['bbox'],o['bbox'])
        if d<60 or ov>0.2:   # detection criterion (documented)
            tp+=1;used.add(i);ious.append(ov);cdists.append(round(d,1))
            # color accuracy: blob mean color vs GT color
            t=np.array(B.hx2rgb(o['color']))
            mc=np.array(b['mean_color'])
            if np.abs(mc-t).sum()<70*3: col_ok+=1
            col_n+=1
        else: fn+=1
    fp=len(pblobs)-len(used)
    P=tp/(tp+fp) if tp+fp else 0; R=tp/(tp+fn) if tp+fn else 0
    F1=2*P*R/(P+R) if P+R else 0
    # count accuracy per color group
    count_rows=[]
    for pg in preds:
        count_rows.append({'color':color_name(pg['color']),
            'expected':pg['expected_count'],'predicted':len(pg['blobs']),
            'accurate':pg['expected_count']==len(pg['blobs'])})
    count_acc=sum(r['accurate'] for r in count_rows)/max(1,len(count_rows))
    # relations via veval (evaluator under test)
    spec=eval_spec_from_gt(gt,gt['spec'].get('eval_override'))
    ev=veval.eval_spatial(png,spec)
    rels=ev.get('relations',[])
    rel_correct=sum(1 for r in rels if r.get('pass') is True)
    rel_total=sum(1 for r in rels if r.get('pass') is not None)
    # GT-declared relations: none in current specs -> rel accuracy over veval's own
    # inferred spec rels is N/A; report veval relation pass-rate honestly
    return {'group':group,'scene':gt['id'],
        'detection':{'tp':tp,'fp':fp,'fn':fn,'precision':round(P,3),
                     'recall':round(R,3),'f1':round(F1,3)},
        'count_accuracy':round(count_acc,3),'count_rows':count_rows,
        'bbox_iou_mean':round(float(np.mean(ious)),3) if ious else None,
        'centroid_dist_mean':round(float(np.mean(cdists)),1) if cdists else None,
        'color_accuracy':round(col_ok/max(1,col_n),3) if col_n else None,
        'n_pred_blobs':len(pblobs),'n_gt_objects':len(gt['objects']),
        'veval_status':ev.get('status'),
        'veval_failures':ev.get('failures',[]),
        'relations':rels,'relation_pass_rate':round(rel_correct/max(1,rel_total),3) if rel_total else None,
        'fpr':round(fp/max(1,len(pblobs)),3),'fnr':round(fn/max(1,len(gt['objects'])),3)}

def main():
    t0=time.time(); scenes=B.group_scenes()
    veval_src=file_sha(os.path.join(HERE,'veval.py'))
    bench_src=file_sha(os.path.join(HERE,'benchmark.py'))
    results=[]
    for group,spec in scenes:
        spec=dict(spec); spec['id']=B._id(group)
        png,gt=B.generate_scene(spec)
        # Phase 5: verify GT independently BEFORE scoring
        v=bench_verify.verify_gt(os.path.join(B.OUT,gt['id']+'.gt.json'))
        m=score_scene(png,gt,group)
        m['gt_verified']=v['pass']
        # archive record (append-only, unique dir per scene)
        adir=os.path.join(ARCH,gt['id']);os.makedirs(adir,exist_ok=True)
        rec={'benchmark_id':gt['id'],'group':group,'ts':time.time(),
             'files':{},'versions':{'veval_sha256':veval_src,'benchmark_sha256':bench_src},
             'gt_verified':v['pass'],'gt_verify_detail':v['objects'],
             'metrics':m,'spec':gt['spec'],
             'limitations':['color-mask detection, not semantic',
                            'bbox IoU from benchmark predictor, not veval',
                            'veval relation pass-rate is self-referential']}
        for f in (png,os.path.join(B.OUT,gt['id']+'.gt.json')):
            rec['files'][os.path.basename(f)]={'sha256':file_sha(f),'bytes':os.path.getsize(f)}
        json.dump(rec,open(os.path.join(adir,'record.json'),'w'),indent=1)
        with open(IDX,'a') as f:
            f.write(json.dumps({'id':gt['id'],'group':group,'gt_verified':v['pass'],
                'f1':m['detection']['f1'],'ts':time.time()})+'\n')
        results.append(m)
        d=m['detection']
        print(f"{group:18s} P={d['precision']:.2f} R={d['recall']:.2f} F1={d['f1']:.2f} "
              f"cnt={m['count_accuracy']:.2f} iou={m['bbox_iou_mean']} veval={m['veval_status']} "
              f"gtv={'OK' if v['pass'] else 'FAIL'}")
    # aggregate
    agg={}
    for m in results: agg.setdefault(m['group'],[]).append(m)
    summary={}
    for g,ms in agg.items():
        ds=[m['detection'] for m in ms]
        summary[g]={'n':len(ms),
            'precision':round(sum(d['precision'] for d in ds)/len(ds),3),
            'recall':round(sum(d['recall'] for d in ds)/len(ds),3),
            'f1':round(sum(d['f1'] for d in ds)/len(ds),3),
            'count_accuracy':round(sum(m['count_accuracy'] for m in ms)/len(ms),3),
            'bbox_iou':round(float(np.mean([m['bbox_iou_mean'] for m in ms if m['bbox_iou_mean'] is not None])),3) if any(m['bbox_iou_mean'] is not None for m in ms) else None,
            'fpr':round(sum(m['fpr'] for m in ms)/len(ms),3),
            'fnr':round(sum(m['fnr'] for m in ms)/len(ms),3),
            'gt_all_verified':all(m['gt_verified'] for m in ms)}
    out={'ts':time.time(),'duration_s':round(time.time()-t0,1),'n_scenes':len(results),
         'evaluator':'veval.py + benchmark.predict (color-mask CCL)',
         'versions':{'veval_sha256':veval_src,'benchmark_sha256':bench_src},
         'per_scene':results,'per_group':summary,
         'overall':{'f1':round(float(np.mean([m['detection']['f1'] for m in results])),3),
                    'precision':round(float(np.mean([m['detection']['precision'] for m in results])),3),
                    'recall':round(float(np.mean([m['detection']['recall'] for m in results])),3),
                    'count_accuracy':round(float(np.mean([m['count_accuracy'] for m in results])),3),
                    'gt_verified_scenes':sum(1 for m in results if m['gt_verified'])},
         'archive':'bench_archive/ (append-only, sha256 per file)'}
    json.dump(out,open(os.path.join(ARCH,'summary.json'),'w'),indent=1)
    print('\n=== OVERALL ===')
    print(json.dumps(out['overall'],indent=1))
    print('summary ->',os.path.join(ARCH,'summary.json'))
    return out

if __name__=='__main__':
    main()
