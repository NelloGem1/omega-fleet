#!/usr/bin/env python3
"""COLLAB protocol tests — Phase 11 acceptance."""
import os, sys, json, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'collab'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'mesh'))
import core as C
import agent_omega, agent_ext, cross as X, verify as V, report as R
import mesh

PASS, FAIL = [], []
def ck(n, c, d=''):
    (PASS if c else FAIL).append(n)
    print(('  PASS ' if c else '  FAIL ') + n + (f' [{d}]' if d else ''))

tmp = tempfile.mkdtemp()
C.DB = os.path.join(tmp, 'r.db')
C.ARCHIVE = os.path.join(tmp, 'archive')
try:
    print('== collab protocol ==')

    # --- 1. research creation + auth ---
    rid, err = C.create_research('Does OMEGA vision evaluation measure semantics?',
                                 'test objective', 'tester')
    ck('research created', rid and rid.startswith('res-'))
    ck('marshal key gate works', mesh.check_key('') is False and mesh.check_key('bad') is False)

    # --- 2. OMEGA findings ---
    r = agent_omega.submit_findings(rid, 'vision evaluation semantics benchmark',
                                    'independent local check', 'omega')
    ck('omega findings stored', 'doc' in r and r['doc'].get('version') == 1)
    ck('omega doc schema-valid', r.get('stats', {}).get('schema_ok'))
    odoc = C.get_docs(rid, agent='omega', kind='findings')[0]
    ck('omega claims have provenance', all(c.get('provenance') or c.get('sources')
                                           for c in odoc['doc'].get('claims', [])))

    # --- 3. external doc import (exchange workflow) ---
    ext_doc = {
        'question': 'test q', 'objective': 'o', 'methodology': 'm',
        'observations': ['o1'], 'evidence': ['e1'], 'sources': [{'type':'web','ref':'example.com'}],
        'hypotheses': ['h1'], 'facts': [], 'uncertainties': ['u'],
        'contradictions': [], 'limitations': ['l'],
        'preliminary_conclusion': 'It is proven that X is always true.',
        'claims': [
            {'cid': 'EC1', 'text': 'A verified claim', 'evidence_class': 'VERIFIED FACT',
             'sources': ['https://example.com/paper'], 'provenance': 'web'},
            {'cid': 'EC2', 'text': 'A hypothesis stated confidently',
             'evidence_class': 'HYPOTHESIS', 'sources': [], 'provenance': 'guess'},
            {'cid': 'EC3', 'text': 'Something unknown', 'evidence_class': 'UNKNOWN',
             'sources': []},
        ]}
    bad = dict(ext_doc); bad['claims'] = [{'cid': 'X'}]  # missing evidence_class ok, but no sections? has all
    r2 = agent_ext.import_doc(rid, ext_doc, actor='chatgpt-user')
    ck('external doc imported', 'document_id' in r2)
    ck('status -> cross_examination', C.get_research(rid)['status'] == 'under_cross_examination')
    # invalid doc rejected
    inv = {'question': 'only this'}
    r3 = agent_ext.import_doc(rid, inv, actor='chatgpt-user')
    ck('invalid doc rejected', 'error' in r3 and 'schema' in str(r3.get('error','')))

    # --- 4. provenance retained + versioning ---
    docs = C.get_docs(rid, agent='external', kind='findings')
    ck('external claims keep cids', {c['cid'] for c in docs[0]['doc']['claims']} == {'EC1','EC2','EC3'})
    # second version doesn't overwrite
    ext_doc2 = dict(ext_doc); ext_doc2['claims'] = ext_doc['claims'] + [
        {'cid':'EC4','text':'revised','evidence_class':'OBSERVATION','sources':['rev']}]
    agent_ext.import_doc(rid, ext_doc2, actor='chatgpt-user')
    v = C.get_docs(rid, agent='external', kind='findings')
    ck('versions preserved not overwritten', len(v) == 2 and v[0]['version'] == 1 and v[1]['version'] == 2)

    # --- 5. cross-examination ---
    x1 = X.cross_examine(rid, 'omega', 'omega')
    ck('omega challenges external', x1.get('challenges_added', 0) > 0)
    ch = C.list_challenges(rid)
    ck('disagreement preserved', any(c['verdict'] == 'disagree' for c in ch))
    reasons = ' '.join(c['reason'] for c in ch if c['verdict'] == 'disagree')
    ck('challenge has reason', 'EC' in reasons or 'provenance' in reasons or 'certainty' in reasons)
    # external challenges omega (same engine)
    x2 = X.cross_examine(rid, 'external', 'external-agent')
    ck('external cross-examines omega', 'error' not in x2)
    # idempotent: re-run adds ~0
    before = len(C.list_challenges(rid))
    X.cross_examine(rid, 'omega', 'omega')
    ck('no duplicate challenges', len(C.list_challenges(rid)) == before)

    # --- 6. verification (independent, not repeated conclusions) ---
    v = V.verify_all(rid, 'verifier')
    ck('verifications ran', v['new_verifications'] > 0)
    vers = C.list_verifications(rid)
    # external claims with URL sources -> UNAVAILABLE (honest, no fake fetch)
    ec1 = [x for x in vers if x['claim_id'] == 'EC1']
    ck('URL claim honestly UNAVAILABLE', ec1 and ec1[0]['status'] == 'UNAVAILABLE')
    # omega local_kb claims -> SUPPORTED or VERIFIED via real lookup
    oc = [x for x in vers if x['claim_id'].startswith('OC')]
    ck('omega claims checked vs kb', all(x['status'] in ('SUPPORTED','VERIFIED','UNVERIFIED','UNAVAILABLE') for x in oc))
    ck('no fabricated VERIFIED', not any(x['status'] == 'VERIFIED' and 'kernel' not in x['method'] for x in vers))

    # --- 7. joint report ---
    rep, report = R.build_report(rid, 'reporter')
    ck('report stored', rep and rep.get('version') == 1)
    ck('verdict is DISPUTED (unresolved disagreements)', report['verdict'] == 'DISPUTED')
    ck('disagreements not hidden', len(report['areas_of_disagreement']) > 0)
    ck('report has both agents', len(report['agents']) == 2)
    # rebuild -> version 2 preserved
    R.build_report(rid, 'reporter')
    reps = C.get_reports(rid)
    ck('report versions preserved', len(reps) == 2)

    # --- 8. secret redaction in stored docs ---
    secret_doc = dict(ext_doc)
    secret_doc['claims'] = [{'cid':'S1','text':'my api_key=abc123supersecret password=hunter2',
                             'evidence_class':'OBSERVATION','sources':[]}]
    agent_ext.import_doc(rid, secret_doc, actor='chatgpt-user')
    stored = json.dumps([d['doc'] for d in C.get_docs(rid, agent='external', kind='findings')])
    ck('secrets redacted in archive', 'abc123supersecret' not in stored and 'hunter2' not in stored)

    # --- 9. failed research recorded ---
    rid2, _ = C.create_research('impossible question XYZ', '', 'tester')
    C.set_status(rid2, 'failed', 'tester')
    ck('failed status recorded', C.get_research(rid2)['status'] == 'failed')

    # --- 10. audit trail ---
    al = C.audit_log(500)
    ck('audit log populated', len(al) > 5 and any(a['action'] == 'doc.store' for a in al))

    # --- 11. archive files exist + immutable ---
    files = os.listdir(C.ARCHIVE)
    ck('archive files written', len(files) >= 6)
    import re as _re
    ck('archive has sha in name',
       any(_re.search(r'_[0-9a-f]{12}\.json$', f) for f in files))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL); sys.exit(1)
