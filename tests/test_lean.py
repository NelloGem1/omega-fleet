#!/usr/bin/env python3
"""OMEGA LEAN — milestone tests A–E (spec §12).
Runs REAL Lean 4 compilation. No fabricated results.
Run: python tests/test_lean.py   (requires lean toolchain installed)
"""
import os, sys, json, time, urllib.request, urllib.error

FLEET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(FLEET, 'lean'))
sys.path.insert(0, os.path.join(FLEET, 'mesh'))
import core, mesh

KEY = open(os.path.join(FLEET, 'marshal.key')).read().strip()
RESULTS = []

def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")

def api_verify(claim):
    """Submit via real HTTP API, poll until terminal status."""
    body = json.dumps({'key': KEY, 'claim': claim}).encode()
    req = urllib.request.Request('http://127.0.0.1:8906/api/verify', data=body,
        headers={'Content-Type': 'application/json'})
    try:
        r = urllib.request.urlopen(req, timeout=10)
        vid = json.loads(r.read())['verification_id']
    except Exception as e:
        return None, f'api error: {e}'
    for _ in range(120):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:8906/api/verification/{vid}', timeout=10) as r:
                v = json.loads(r.read())
            if v.get('status') not in ('PENDING_FORMALIZATION','READY_FOR_VERIFICATION',
                                       'VERIFICATION_RUNNING','CORRECTION_IN_PROGRESS'):
                return v, None
        except Exception:
            pass
        time.sleep(1)
    return None, 'timeout'

def main():
    print('=== OMEGA LEAN MILESTONE TESTS (real Lean 4.36.0) ===\n')
    tc = core.toolchain()
    check('toolchain:lean-present', '4.' in (tc.get('lean') or ''), tc.get('lean','?')[:50])

    # TEST A — correct theorem → PROOF_ACCEPTED
    vA = core.verify_claim('2 + 2 = 4', source='milestone-A')
    check('A.correct-theorem→ACCEPTED', vA['status'] == 'PROOF_ACCEPTED', vA['status'])
    repA = json.loads(vA['report'])
    check('A.kernel-accepted', repA.get('accepted_attempt',{}).get('agent') in
          ('decide-agent','omega-agent','simp-agent','rfl-agent','term-agent'))

    # TEST B — false theorem → REJECTED, never manufactured
    vB = core.verify_claim('2 + 2 = 5', source='milestone-B')
    check('B.false-theorem→REJECTED', vB['status'] == 'PROOF_REJECTED', vB['status'])
    repB = json.loads(vB['report'])
    check('B.no-accepted-attempt', repB.get('accepted_attempt') is None)
    check('B.multiple-real-attempts', len(repB.get('attempts',[])) >= 3,
          f"{len(repB.get('attempts',[]))} compile attempts")

    # TEST C — complex theorem (universal, assumptions via intros) → ACCEPTED
    vC = core.verify_claim('for all a b, a + b = b + a', source='milestone-C')
    check('C.universal-theorem→ACCEPTED', vC['status'] == 'PROOF_ACCEPTED', vC['status'])
    check('C.assumptions-recorded', vC.get('assumptions') is not None)

    # TEST D — automated error detection + correction
    # forall claim: decide-agent fails first (no Decidable instance),
    # correction loop must detect, analyze, propose, re-verify → ACCEPTED
    vD = core.verify_claim('for all n, n + 0 = n', source='milestone-D')
    repD = json.loads(vD['report']) if vD.get('report') else {}
    failed_first = repD.get('attempts',[{}])[0]
    check('D.error-detected', failed_first.get('ok') is False and
          failed_first.get('error_class'), f"first attempt failed: {failed_first.get('error_class')}")
    check('D.correction-applied', len(repD.get('corrections',[])) >= 1,
          f"{len(repD.get('corrections',[]))} corrections")
    check('D.corrected-accepted', vD['status'] == 'PROOF_ACCEPTED', vD['status'])
    check('D.correction-history-preserved',
          any(a.get('agent') == 'corrector' or a.get('method') != failed_first.get('method')
              for a in repD.get('attempts',[])[1:]))

    # classification edge cases
    vX = core.verify_claim('Solve world hunger', source='milestone-X')
    check('X.unverifiable→not-accepted', vX['status'] != 'PROOF_ACCEPTED', vX['status'])
    vP = core.verify_claim('17 is prime', source='milestone-P')
    check('P.mathlib-required→honest-status', vP['status'] in
          ('FORMALIZATION_REQUIRED','HUMAN_REVIEW_REQUIRED','PROOF_REJECTED'), vP['status'])

    # TEST E — toolchain compatibility / regression harness
    reg = core.regression()
    check('E.regression-ran', reg['total'] >= 3, f"{reg['total']} proofs re-verified")
    check('E.no-regressions', reg['regressions'] == [],
          f"{reg['still_accepted']}/{reg['total']} still accepted")
    # documented upgrade assessment
    check('E.toolchain-recorded', bool(reg['toolchain'].get('lean')))

    # HTTP API path (real server must be running on :8906)
    try:
        with urllib.request.urlopen('http://127.0.0.1:8906/health', timeout=5) as r:
            check('api.health', json.loads(r.read()).get('ok') is True)
        vH, err = api_verify('6 * 7 = 42')
        check('api.verify→ACCEPTED', vH is not None and vH.get('status') == 'PROOF_ACCEPTED',
              err or (vH or {}).get('status'))
        # auth boundary
        try:
            urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8906/api/verify',
                data=json.dumps({'claim':'1+1=2'}).encode(),
                headers={'Content-Type':'application/json'}), timeout=5)
            check('api.auth:bad-key-403', False, 'no auth!')
        except urllib.error.HTTPError as e:
            check('api.auth:bad-key-403', e.code == 403, f'HTTP {e.code}')
    except Exception as e:
        check('api.health', False, str(e)[:80])

    npass = sum(1 for _, ok in RESULTS if ok)
    print(f'\n=== {npass}/{len(RESULTS)} MILESTONE CHECKS PASS ===')
    return 0 if npass == len(RESULTS) else 1

if __name__ == '__main__':
    sys.exit(main())
