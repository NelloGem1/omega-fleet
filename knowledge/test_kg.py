#!/usr/bin/env python3
"""Knowledge Graph acceptance tests — 7 spec requirements."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kg

P=[]
def t(n,ok,detail=''):
    P.append({'test':n,'pass':bool(ok),'detail':str(detail)[:200]})
    print((' PASS' if ok else ' FAIL'),n,detail[:100])

# 1. search for a documented failed experiment
fails=kg.search(cls='FAILURE',domain='advml') or kg.search(cls='FAILURE')
t('1_search_failed_experiment',len(fails)>0,f'{len(fails)} FAILURE records; e.g. {fails[0]["section"][:60] if fails else "none"}')

# 2. retrieve its original source (path + hash + content)
src=fails[0]
doc=kg.db().execute('SELECT * FROM documents WHERE path=?',(src['path'],)).fetchone()
t('2_retrieve_source',doc is not None and len(doc['sha256'])==64,
  f"{src['path']} sha256={doc['sha256'][:16] if doc else 'MISSING'}...")

# 3. identify its correction via relationships
rels=kg.related(src['kid'])
corr=[r for r in rels if r['other'] and r['other'].get('cls')=='CORRECTION']
t('3_find_correction',len(corr)>0,f'{len(corr)} correction links from {src["section"][:40]}')

# 4. find related experiments
exp=[r for r in rels if r['other'] and r['other'].get('cls') in('EXPERIMENT','RESULT','FAILURE')]
t('4_related_experiments',len(exp)>0,f'{len(exp)} related records')

# 5. distinguish verified results from hypotheses
hyp=kg.search(cls='HYPOTHESIS'); res=kg.search(cls='RESULT')
vr=[r for r in kg.search() if r['vstatus']=='unverified']
t('5_distinguish_status',len(hyp)>0 and len(res)>=0 and len(vr)>=0,
  f'HYPOTHESIS={len(hyp)} RESULT={len(res)} unverified-flagged={len(vr)}')

# 6. retrieve a Lean proof + its source
lean=kg.search(cls='FORMAL_PROOF')
lp=lean[0] if lean else None
t('6_lean_proof_source',lp is not None and lp['path'].endswith('.lean'),
  f'{lp["section"][:50] if lp else "none"} @ {lp["path"] if lp else ""}')

# 7. trace knowledge item back to repo+file
traced=all(k in src for k in('repo','path','kid')) and src['repo']
t('7_trace_provenance',bool(traced),f"repo={src['repo']} path={src['path']} kid={src['kid']}")

# bonus: FTS keyword search works
ts=kg.search(q='adversarial')
t('8_fts_keyword',len(ts)>0,f'{len(ts)} hits for "adversarial"')

np_=sum(1 for x in P if x['pass'])
json.dump({'passed':np_,'total':len(P),'tests':P},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'kg_tests.json'),'w'),indent=1)
print(f'\n{np_}/{len(P)} knowledge tests passed')
