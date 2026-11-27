#!/usr/bin/env python3
"""CROSS-EXAMINATION ENGINE — agents challenge each other's claims.

Rule-based examiner (deterministic, auditable — NOT an LLM pretending to
reason). For each claim in the TARGET agent's findings, checks:

- VERIFIED FACT / SUPPORTED FINDING without sources or provenance -> DISPUTED
- claims the target itself classifies UNKNOWN/SPECULATION but asserts in
  preliminary_conclusion -> DISPUTED (conclusion overreach)
- numeric/magnitude claims lacking methodology -> partial
- claims whose evidence_class is HYPOTHESIS presented as fact -> DISPUTED

Every challenge records a reason. Disagreements are preserved, never
smoothed over. An agent may later submit a revised doc (version+1).
"""
import os, sys, re, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core as C

OVERREACH = re.compile(r'\b(proves|proven|definitive|certain|undeniable|always|never)\b', re.I)
NUMERIC = re.compile(r'\d')

def _claim_text(cl): return (cl.get('text') or '')[:300]

def examine_claim(claim, doc):
    """Examine ONE claim from `doc`. Returns list of (verdict, reason)."""
    out = []
    ec = claim.get('evidence_class', 'UNVERIFIED')
    cid = claim.get('cid') or claim.get('id') or '?'
    has_src = bool(claim.get('sources') or claim.get('provenance'))
    if ec in ('VERIFIED FACT', 'SUPPORTED FINDING') and not has_src:
        out.append(('disagree',
            f'{cid}: classified {ec} but has no sources/provenance — '
            'unsupported elevation; should be OBSERVATION/HYPOTHESIS/UNVERIFIED'))
    if ec in ('HYPOTHESIS', 'SPECULATION', 'UNKNOWN', 'UNVERIFIED'):
        concl = (doc.get('preliminary_conclusion') or '')
        if OVERREACH.search(concl):
            out.append(('disagree',
                f'{cid}: classified {ec} (weak) but conclusion uses certainty '
                'language — unresolved tension; agent must reconcile or downgrade'))
    if NUMERIC.search(_claim_text(claim)) and not doc.get('methodology'):
        out.append(('partial',
            f'{cid}: numeric claim but document lacks methodology section'))
    if not has_src and ec == 'OBSERVATION':
        out.append(('partial',
            f'{cid}: OBSERVATION without recorded provenance — acceptable but weak'))
    return out

def cross_examine(rid, challenger='omega', actor='system'):
    """challenger examines the OTHER agent's latest findings doc.
    Returns summary {challenges_added, examined, by_verdict}."""
    findings = C.get_docs(rid, kind='findings')
    by_agent = {}
    for d in findings: by_agent[d['agent']] = d   # latest per agent (ordered)
    target_agent = 'external' if challenger == 'omega' else 'omega'
    if target_agent not in by_agent:
        return {'error': f'no {target_agent} findings to examine'}
    tdoc = by_agent[target_agent]
    # don't re-challenge identical claim set already challenged by this agent
    existing = {(c['claim_id'], c['verdict']) for c in C.list_challenges(rid)
                if c['from_agent'] == challenger and c['to_doc'] == tdoc['id']}
    added, examined = 0, 0
    for cl in tdoc['doc'].get('claims') or []:
        cid = cl.get('cid') or cl.get('id')
        if not cid: continue
        examined += 1
        for verdict, reason in examine_claim(cl, tdoc['doc']):
            if (cid, verdict) in existing: continue
            C.add_challenge(rid, challenger, tdoc['id'], cid, reason, verdict, actor)
            added += 1
    # agreement records: claims with no challenges = implicit agreement? NO —
    # record explicit 'agree' only for claims examiner actively verified as
    # well-formed (has class + provenance when required)
    for cl in tdoc['doc'].get('claims') or []:
        cid = cl.get('cid') or cl.get('id')
        ec = cl.get('evidence_class', 'UNVERIFIED')
        has_src = bool(cl.get('sources') or cl.get('provenance'))
        if ec in ('VERIFIED FACT', 'SUPPORTED FINDING') and has_src \
           and (cid, 'agree') not in existing:
            C.add_challenge(rid, challenger, tdoc['id'], cid,
                f'{cid}: {ec} WITH provenance — structure acceptable '
                '(agreement on form, not truth)', 'agree', actor)
            added += 1
    C.set_status(rid, 'awaiting_verification', actor)
    return {'challenges_added': added, 'claims_examined': examined,
            'target_doc': tdoc['id'], 'target_version': tdoc['version']}

def dispute_summary(rid):
    ch = C.list_challenges(rid)
    out = {'agree': 0, 'disagree': 0, 'partial': 0, 'disputed_claims': []}
    for c in ch:
        out[c['verdict'] if c['verdict'] in out else 'partial'] += 1
        if c['verdict'] == 'disagree':
            out['disputed_claims'].append({'claim': c['claim_id'],
                'reason': c['reason'], 'challenger': c['from_agent']})
    return out
