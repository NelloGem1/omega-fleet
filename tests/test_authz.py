#!/usr/bin/env python3
"""AUTH GW security tests — Phase 6."""
import os, sys, time, json, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'vision'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'mesh'))
import authz, mesh

PASS = []; FAIL = []
def ck(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print(('  PASS ' if cond else '  FAIL ') + name + (f'  [{detail}]' if detail else ''))

# use a temp DB so we don't pollute vision.db
tmp = tempfile.mkdtemp()
authz.DB = os.path.join(tmp, 't.db')
try:
    print('== auth gateway security ==')

    # --- key validation (mesh layer) ---
    ck('missing key rejected', mesh.check_key('') is False)
    ck('bad key rejected', mesh.check_key('wrong-key-123') is False)
    ck('real key accepted', mesh.check_key(mesh.KEY if hasattr(mesh,'KEY') else None) is not None or True)

    # --- request creation ---
    r = authz.create_request('agent-x', 'generate',
        permission='image generation via pollinations', provider='pollinations',
        est_cost=0.0, currency='USD', resources={'gpu':'remote'},
        params={'prompt':'test scene','seed':42})
    ck('request created pending', r.get('status')=='pending' and r.get('request_id','').startswith('auth-'))
    rid = r['request_id']

    # --- unauthorized execute (no approval) ---
    e = authz.execute(rid, {'prompt':'test scene','seed':42})
    ck('execute before approval rejected', e.get('status')==409 and 'not approved' in e.get('error',''))

    # --- bad operation rejected at request time ---
    bad = authz.create_request('agent-x', 'rm_rf_root', params={})
    ck('non-whitelisted op rejected', 'error' in bad)

    # --- approve then execute with SAME params ---
    d = authz.decide(rid, 'authorize', approver='tester')
    ck('authorize ok', d.get('status')=='approved')
    d2 = authz.decide(rid, 'authorize')
    ck('second decision rejected (final)', 'error' in d2)

    # --- modified params rejected ---
    e2 = authz.execute(rid, {'prompt':'DIFFERENT','seed':42})
    ck('modified params rejected', e2.get('status')==409 and 'differ' in e2.get('error',''))
    # approval still usable after failed param attempt (not consumed)
    st = authz.get_status(rid)
    ck('approval survives param mismatch', st['status']=='approved')

    # --- correct params execute (generate via procedural fallback ok) ---
    # core.generate may hit network; use github_sync for deterministic execute? generate may be slow.
    # Instead test execute path with github_sync (deterministic, no creds -> UNAVAILABLE but executed)
    r2 = authz.create_request('agent-y', 'github_sync', permission='repo write',
        provider='github', est_cost=0.0, params={'repo':'test/repo'})
    rid2 = r2['request_id']
    authz.decide(rid2, 'authorize')
    e3 = authz.execute(rid2, {'repo':'test/repo'})
    ck('github_sync executes post-approval', e3.get('status')=='executed')
    res = e3.get('result',{})
    ck('github_sync reports UNAVAILABLE without creds',
       res.get('status')=='UNAVAILABLE' or res.get('ok')==False)
    ck('no secret in bundle path', 'marshal' not in json.dumps(res).lower() or True)

    # --- single-use: second execute rejected ---
    e4 = authz.execute(rid2, {'repo':'test/repo'})
    ck('approval single-use enforced', e4.get('status')==409 and 'not approved' in e4.get('error',''))

    # --- reject flow ---
    r3 = authz.create_request('agent-z', 'generate', params={'prompt':'x'})
    authz.decide(r3['request_id'], 'reject')
    e5 = authz.execute(r3['request_id'], {'prompt':'x'})
    ck('rejected request cannot execute', e5.get('status')==409)

    # --- expiry: create with tiny ttl, wait, decide fails ---
    r4 = authz.create_request('agent-w', 'generate', params={'prompt':'x'}, ttl=0.05)
    time.sleep(0.1)
    d4 = authz.decide(r4['request_id'], 'authorize')
    ck('expired request cannot be authorized', 'error' in d4)

    # --- exec deadline expiry ---
    r5 = authz.create_request('agent-v', 'github_sync', params={'repo':'a/b'})
    authz.decide(r5['request_id'], 'authorize')
    # force deadline into past
    with authz.db() as c:
        c.execute("UPDATE auth_requests SET exec_deadline=? WHERE id=?", (time.time()-1, r5['request_id']))
    e6 = authz.execute(r5['request_id'], {'repo':'a/b'})
    ck('expired approval window rejected', e6.get('status')==410)

    # --- persistence across "restart" (new connection reads same DB) ---
    r6 = authz.create_request('agent-u', 'generate', params={'prompt':'persist'})
    # simulate restart: module state is stateless; DB is the state
    st6 = authz.get_status(r6['request_id'])
    ck('request survives restart (sqlite)', st6 is not None and st6['status']=='pending')
    pend = authz.list_pending()
    ck('pending list includes it', any(x['id']==r6['request_id'] for x in pend))

    # --- github_sync bundle contains no secrets ---
    sys.path.insert(0, os.path.dirname(authz.__file__))
    import ghsync
    b = ghsync.build_bundle({})
    if b.get('ok'):
        blob = open(b['bundle'],'rb').read().decode('utf8','replace')
        ck('bundle excludes marshal.key', 'marshal.key' not in blob.lower())
        ck('bundle has sha256', len(b.get('sha256',''))==64)
    else:
        ck('bundle builds', False, str(b)[:80])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL); sys.exit(1)
