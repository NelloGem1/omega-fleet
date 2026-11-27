#!/usr/bin/env python3
"""EGGS integration tests — Phase 7 acceptance. Live server :8910 + wallet :8909."""
import json, time, urllib.request, urllib.error, uuid

STORE = 'http://127.0.0.1:8910'
WALLET = 'http://127.0.0.1:8909'
PASS, FAIL = [], []
def ck(n, c, d=''):
    (PASS if c else FAIL).append(n)
    print(('  PASS ' if c else '  FAIL ') + n + (f' [{d}]' if d else ''))

def get(base, path, tok=None):
    r = urllib.request.Request(base + path)
    if tok: r.add_header('Authorization', 'Bearer ' + tok)
    try: return json.loads(urllib.request.urlopen(r, timeout=10).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())

def post(base, path, obj, tok=None):
    r = urllib.request.Request(base + path, data=json.dumps(obj).encode(),
        headers={'Content-Type': 'application/json'})
    if tok: r.add_header('Authorization', 'Bearer ' + tok)
    try: return json.loads(urllib.request.urlopen(r, timeout=15).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())

try:
    print('== store eggs integration ==')
    prods = get(STORE, '/api/products')['products']
    skus = [p['sku'] for p in prods]
    ck('base products registered (catalog may grow via approvals)', len(prods) >= 4, str(skus))
    ck('bread preserved', 'bread' in skus)
    ck('candy preserved', 'candy' in skus)
    ck('juice preserved', 'juice' in skus)
    ck('eggs registered', 'eggs' in skus)
    ck('product IDs unique', len(set(skus)) == len(skus))
    eggs = next(p for p in prods if p['sku'] == 'eggs')
    ck('eggs marked free_only', eggs.get('free_only') is True)
    ck('eggs claims no stock', eggs.get('stock') == 0)

    pol = get(STORE, '/api/free/policy')
    ck('policy: exactly 2 of 4', 'exactly 2 of 4' in pol['rule'])
    ck('policy catalog includes all 4 base', all(s in pol['catalog'] for s in ('bread','candy','juice','eggs')))
    ck('policy still ₱0/0cr', pol['price'] == 0 and pol['credit_deduction'] == 0)

    contrib = get(STORE, '/api/free/contributions')['contributions']
    ck('contribution record exists', len(contrib) >= 1)
    c0 = contrib[0]
    ck('contribution attribution accurate',
       c0['source'] == 'ChatGPT' and c0['product'] == 'eggs' and c0['kind'] == 'ai_proposal')
    ck('contribution preserves originals', c0['preserved'] == ['bread', 'candy', 'juice'])

    # --- invalid product rejection (free order, no auth needed to reach validation? auth first) ---
    # register a wallet user for authenticated paths
    em = f'eggs-test-{uuid.uuid4().hex[:8]}@test.local'
    reg = post(WALLET, '/api/register', {'email': em, 'password': 'testpass123', 'consent': True})
    tok = reg.get('token')
    ck('test wallet user created', bool(tok))

    d = {'name': 'T', 'phone': '1', 'address': 'a', 'city': 'c'}
    r_bad = post(STORE, '/api/free/order', {'selections': ['bread', 'eggs', 'bogus'], 'delivery': d}, tok)
    ck('3 selections rejected (limit=2 preserved)', 'error' in r_bad)
    r_bad2 = post(STORE, '/api/free/order', {'selections': ['bread', 'bogus'], 'delivery': d}, tok)
    ck('invalid sku rejected', 'invalid sku' in str(r_bad2.get('error', '')))
    r_dup = post(STORE, '/api/free/order', {'selections': ['bread', 'bread'], 'delivery': d}, tok)
    ck('duplicate selection rejected', 'duplicate' in str(r_dup.get('error', '')))

    # --- eggs IS selectable in free choice ---
    r_eggs = post(STORE, '/api/free/order',
                  {'selections': ['eggs', 'juice'], 'delivery': d,
                   'idem_key': 'eggs-test-' + uuid.uuid4().hex[:8]}, tok)
    ck('eggs selectable in free choice', 'order_id' in r_eggs, str(r_eggs)[:120])
    if 'order_id' in r_eggs:
        ck('free order ₱0 / 0 credits', r_eggs.get('payment') == '₱0.00' and r_eggs.get('credits_deducted') == 0)
        ck('no real delivery claimed', r_eggs.get('status') in ('PREPARING', 'RESOURCE_PENDING'))

    # --- eggs NOT purchasable in paid cart ---
    bal_before = get(WALLET, '/api/me', tok).get('available')
    r_paid = post(STORE, '/api/checkout', {'items': [{'sku': 'eggs', 'qty': 1}],
                   'idem_key': 'eggs-paid-' + uuid.uuid4().hex[:8]}, tok)
    ck('eggs rejected from paid cart', 'error' in r_paid, str(r_paid)[:100])
    bal_after = get(WALLET, '/api/me', tok).get('available')
    ck('no wallet deduction on rejected eggs purchase', bal_before == bal_after)

    # --- existing orders still accessible ---
    ords = get(STORE, '/api/orders', tok)
    ck('orders endpoint intact', 'orders' in ords)
    ford = get(STORE, '/api/free/orders', tok)
    ck('free orders endpoint intact', 'orders' in ford)

    # --- UI checks (static) ---
    html = open(r'C:\Users\neilh\fleet\store\index.html', encoding='utf8').read()
    ck('UI has eggs emoji', "eggs:'🥚'" in html)
    ck('UI attribution present', 'FOURTH PRODUCT PROPOSED BY CHATGPT' in html)
    ck('UI dynamic catalog (no hardcoded 3)', "['bread','candy','juice'].map" not in html)
    ck('UI paid store filters free_only', 'free_only' in html)
finally:
    pass

print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL)
