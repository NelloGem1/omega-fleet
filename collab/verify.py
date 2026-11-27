#!/usr/bin/env python3
"""INDEPENDENT VERIFICATION ENGINE.

Does NOT repeat agent conclusions. For each claim it asks: what independent
check can actually be run?

- local_kb:<kid> provenance -> look up record in knowledge/kb.db, confirm it
  exists and report its own vstatus. VERIFIED only if the record itself is
  kernel-checked; otherwise SUPPORTED (exists) with original status noted.
- local_file:<path> -> confirm file exists + sha256 recorded.
- fleet path sources -> confirm file exists.
- external claims with URLs -> UNAVAILABLE (no fetch in verifier v1; honest).
- numeric claims -> UNVERIFIED unless a registered recomputation exists.

Nothing is promoted without a check that actually ran.
"""
import os, sys, re, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
FLEET = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FLEET, 'knowledge'))
import core as C

def _sha_file(p):
    h = hashlib.sha256()
    try:
        with open(p, 'rb') as f:
            for ch in iter(lambda: f.read(1 << 20), b''): h.update(ch)
        return h.hexdigest()
    except Exception: return None

def verify_claim(claim, actor='verifier'):
    """Run the strongest available independent check for one claim.
    Returns dict ready for C.add_verification."""
    cid = claim.get('cid') or claim.get('id') or '?'
    ec = claim.get('evidence_class', 'UNVERIFIED')
    prov = claim.get('provenance') or ''
    srcs = claim.get('sources') or []
    # 1. local KB provenance — real lookup
    m = re.match(r'local_kb:(\S+)', prov)
    if m:
        kid = m.group(1)
        try:
            import kg
            rec = kg.search(kid=kid)
            if rec:
                r = rec[0]
                st = 'VERIFIED' if r.get('vstatus') == 'kernel-checked' else 'SUPPORTED'
                return {'claim_id': cid, 'method': f'kb.db lookup kid={kid}',
                        'result': {'found': True, 'vstatus': r.get('vstatus'),
                                   'cls': r.get('cls'), 'path': r.get('path')},
                        'status': st}
            return {'claim_id': cid, 'method': f'kb.db lookup kid={kid}',
                    'result': {'found': False}, 'status': 'UNVERIFIED'}
        except Exception as e:
            return {'claim_id': cid, 'method': 'kb.db lookup',
                    'result': {'error': str(e)[:200]}, 'status': 'UNAVAILABLE'}
    # 2. local file provenance — existence + hash
    m = re.match(r'local_file:(.+)', prov)
    if m:
        rel = m.group(1)
        p = rel if os.path.isabs(rel) else os.path.join(FLEET, rel)
        if os.path.isfile(p):
            return {'claim_id': cid, 'method': f'file existence+sha256 {rel}',
                    'result': {'exists': True, 'sha256': _sha_file(p),
                               'bytes': os.path.getsize(p)}, 'status': 'SUPPORTED'}
        return {'claim_id': cid, 'method': f'file existence {rel}',
                'result': {'exists': False}, 'status': 'UNVERIFIED'}
    # 3. fleet-relative source paths
    for s in srcs:
        ref = s.get('ref') if isinstance(s, dict) else str(s)
        p = os.path.join(FLEET, ref) if not os.path.isabs(str(ref)) else str(ref)
        if os.path.isfile(p):
            return {'claim_id': cid, 'method': f'source file exists {ref}',
                    'result': {'exists': True, 'sha256': _sha_file(p)},
                    'status': 'SUPPORTED'}
    # 4. http(s) sources — no fetch in v1, honest UNAVAILABLE
    if any(str(s).startswith('http') for s in srcs):
        return {'claim_id': cid, 'method': 'external URL fetch',
                'result': {'note': 'verifier v1 does not fetch URLs'},
                'status': 'UNAVAILABLE'}
    # 5. nothing checkable
    return {'claim_id': cid, 'method': 'no independent check available',
            'result': {'note': f'evidence_class={ec}, no verifiable provenance'},
            'status': 'UNVERIFIED'}

def verify_all(rid, actor='verifier'):
    """Verify every claim across both agents' findings. Returns summary."""
    claims = C.all_claims(rid)
    done = {(v['claim_id'], v['method']) for v in C.list_verifications(rid)}
    counts = {}
    for item in claims:
        cl = item['claim']
        cid = cl.get('cid') or cl.get('id')
        # skip if already verified with same method this claim set
        probe = verify_claim(cl)
        key = (cid, probe['method'])
        if key in done: continue
        C.add_verification(rid, cid, probe['method'], probe['result'],
                           probe['status'], actor)
        counts[probe['status']] = counts.get(probe['status'], 0) + 1
        done.add(key)
    return {'claims_seen': len(claims), 'new_verifications': sum(counts.values()),
            'by_status': counts}
