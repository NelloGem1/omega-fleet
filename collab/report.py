#!/usr/bin/env python3
"""JOINT RESEARCH REPORT — unified assessment.

Never hides disagreements. Verdict logic is deterministic and conservative:
- VERIFIED: every disputed-checked claim verified AND no unresolved DISPUTED claims
- PARTIALLY VERIFIED: some claims verified, none disputed-unresolved
- SUPPORTED BUT INCOMPLETE: findings exist but verification mostly UNAVAILABLE/UNVERIFIED
- DISPUTED: unresolved disagree challenges exist
- UNVERIFIED: no verification could run
- INCONCLUSIVE: missing one/both agents' findings
"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core as C
import cross as X

def build_report(rid, actor='reporter'):
    res = C.get_research(rid)
    if not res: return None, 'no such research'
    findings = C.get_docs(rid, kind='findings')
    latest = {}
    for d in findings: latest[d['agent']] = d   # ordered -> last is newest version
    agents = set(latest)
    challenges = C.list_challenges(rid)
    vers = C.list_verifications(rid)
    dispute = X.dispute_summary(rid)
    docs_meta = [{'agent': d['agent'], 'version': d['version'],
                  'sha256': d['sha256'][:16], 'claims': len(d['doc'].get('claims') or []),
                  'conclusion': (d['doc'].get('preliminary_conclusion') or '')[:300]}
                 for d in latest.values()]
    ver_by_status = {}
    for v in vers: ver_by_status[v['status']] = ver_by_status.get(v['status'], 0) + 1
    # verdict
    if 'omega' not in agents or 'external' not in agents:
        verdict = 'INCONCLUSIVE'
        why = 'requires findings from BOTH agents; missing: ' + \
              ','.join(a for a in ('omega','external') if a not in agents)
    elif dispute['disagree'] > 0:
        verdict = 'DISPUTED'
        why = f"{dispute['disagree']} unresolved disagreement(s) — preserved, not smoothed"
    elif not vers:
        verdict = 'UNVERIFIED'
        why = 'no independent verification has been run'
    elif ver_by_status.get('VERIFIED', 0) == len(vers):
        verdict = 'VERIFIED'
        why = 'all claims independently verified'
    elif ver_by_status.get('SUPPORTED', 0) + ver_by_status.get('VERIFIED', 0) > 0 \
         and ver_by_status.get('UNVERIFIED', 0) + ver_by_status.get('UNAVAILABLE', 0) == 0:
        verdict = 'PARTIALLY VERIFIED'
        why = 'claims verified or supported; no unverified remainder'
    else:
        verdict = 'SUPPORTED BUT INCOMPLETE'
        why = 'some support exists but verification coverage is incomplete'
    report = {
        'research_id': rid,
        'question': res['question'],
        'generated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'agents': docs_meta,
        'areas_of_agreement': [c for c in challenges if c['verdict'] == 'agree'],
        'areas_of_disagreement': dispute['disputed_claims'],
        'challenge_counts': {k: dispute[k] for k in ('agree', 'disagree', 'partial')},
        'verification_summary': ver_by_status,
        'unsupported_claims': [c['claim_id'] for c in challenges
                               if c['verdict'] == 'disagree'],
        'remaining_uncertainties': [
            'Agent agreement is not proof — only independent verification counts.',
            'External agent backend identity is self-declared unless cryptographically bound.',
        ],
        'verdict': verdict,
        'verdict_reason': why,
        'recommendations': [
            'Run independent experiments for DISPUTED claims.',
            'Fetch primary sources for UNAVAILABLE verifications.',
            'Request revised findings (v+1) from the disagreeing agent.',
        ],
        'documents': [{'agent': d['agent'], 'kind': d['kind'], 'version': d['version'],
                       'id': d['id']} for d in C.get_docs(rid)],
    }
    r = C.store_report(rid, report, verdict, actor)
    status = 'completed' if verdict in ('VERIFIED', 'PARTIALLY VERIFIED') else \
             'inconclusive' if verdict == 'INCONCLUSIVE' else 'investigating'
    C.set_status(rid, status, actor)
    return r, report
