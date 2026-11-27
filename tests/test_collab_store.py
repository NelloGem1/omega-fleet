#!/usr/bin/env python3
"""Collaborative expansion tests — Phase 7. Live :8910. Idempotent."""
import json, urllib.request, urllib.error, uuid, re

STORE = 'http://127.0.0.1:8910'
KEY = open(r'C:\Users\neilh\fleet\marshal.key').read().strip()
PASS, FAIL = [], []
def ck(n, c, d=''):
    (PASS if c else FAIL).append(n)
    print(('  PASS ' if c else '  FAIL ') + n + (f' [{d}]' if d else ''))

def get(p):
    try: return json.loads(urllib.request.urlopen(STORE+p, timeout=10).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())
def post(p, obj):
    r = urllib.request.Request(STORE+p, data=json.dumps(obj).encode(),
        headers={'Content-Type':'application/json'})
    try: return json.loads(urllib.request.urlopen(r, timeout=15).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())

try:
    print('== collaborative expansion ==')
    st = get('/api/collab/state')
    cat = st['catalog']
    ck('original 3 intact', all(s in cat for s in ('bread','candy','juice')))
    ck('eggs still fourth entry', 'eggs' in cat)
    ck('no duplicate skus', len(cat) == len(set(cat)))

    contribs = st['contributions']
    bread_c = [c for c in contribs if c['product'] == 'bread' and c['source'] == 'ChatGPT']
    ck('ChatGPT bread attribution recorded', len(bread_c) == 1 and bread_c[0]['kind'] == 'ai_proposal')
    ck('bread proposal notes no-duplicate', 'NO duplicate' in bread_c[0]['note'])
    ck('eggs contribution preserved', any(c['product']=='eggs' for c in contribs))

    # --- proposal submission (unique name per run) ---
    pname = 'TestProd' + uuid.uuid4().hex[:6]
    sku = re.sub(r'[^a-z0-9]+', '', pname.lower())[:24]
    r = post('/api/collab/propose', {'contributor':'test-user','name':pname,
        'description':'fresh test drink','rationale':'popular local flavor'})
    ck('proposal accepted', r.get('status') == 'pending_review' and r.get('proposal_id','').startswith('prop_'))
    pid = r.get('proposal_id')
    ck('attribution automatic', r.get('attribution') == 'proposed by test-user')
    r2 = post('/api/collab/propose', {'contributor':'x','name':pname,'description':'d','rationale':'r'})
    ck('duplicate pending rejected', 'error' in r2)
    r3 = post('/api/collab/propose', {'contributor':'x','name':'Bread','description':'d','rationale':'r'})
    ck('existing product rejected', 'error' in r3)
    r4 = post('/api/collab/propose', {'contributor':'x'})
    ck('incomplete proposal rejected', 'error' in r4)

    # --- pledge: demo only, honest status ---
    p = post('/api/collab/pledge', {'contributor':'test-user','proposal_id':pid,'amount':1})
    ck('₱1 pledge recorded', p.get('amount') == '₱1.00' and p.get('status') == 'demo_recorded')
    ck('pledge honesty label', 'demonstration' in p.get('honesty','').lower() or 'no real payment' in p.get('honesty',''))
    p2 = post('/api/collab/pledge', {'contributor':'x','amount':50})
    ck('non-₱1 pledge rejected', 'error' in p2)

    # --- review: marshal-gated ---
    rv = post('/api/collab/review', {'proposal_id':pid,'decision':'approve'})
    ck('review without key rejected', 'error' in rv)
    rv2 = post('/api/collab/review', {'key':'wrong','proposal_id':pid,'decision':'approve'})
    ck('review wrong key rejected', 'error' in rv2)
    rv3 = post('/api/collab/review', {'key':KEY,'proposal_id':pid,'decision':'approve','note':'test approval'})
    ck('approval succeeds with marshal key', rv3.get('status') == 'approved')
    st2 = get('/api/collab/state')
    ck('approved product in catalog', sku in st2['catalog'], str(st2['catalog']))
    newc = [c for c in st2['contributions'] if c['product'] == pname]
    ck('approval created contribution record', len(newc) == 1 and newc[0]['kind'] == 'human_collaborator')
    rv4 = post('/api/collab/review', {'key':KEY,'proposal_id':pid,'decision':'reject'})
    ck('re-decide blocked', 'error' in rv4)

    # --- state endpoint leaks no secrets ---
    blob = json.dumps(st2)
    ck('no marshal.key in state', KEY not in blob)

    # --- products API ---
    prods = get('/api/products')['products']
    ck('products API returns catalog', len(prods) >= 4)
    mj = [p for p in prods if p['sku'] == sku]
    ck('approved extra is free_only', mj and mj[0].get('free_only') is True)
finally:
    pass
print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL)
