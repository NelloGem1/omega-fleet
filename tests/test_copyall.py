#!/usr/bin/env python3
"""COPY ALL exporter tests — Phase 9."""
import os, sys, json, tempfile, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'copyall'))
import export_conv as ec

PASS, FAIL = [], []
def ck(n, c, d=''):
    (PASS if c else FAIL).append(n)
    print(('  PASS ' if c else '  FAIL ') + n + (f' [{d}]' if d else ''))

tmp = tempfile.mkdtemp()
try:
    print('== copyall exporter ==')
    # --- redaction unit tests ---
    ec._load_live_secrets()
    out, n = ec.redact('key is Bearer abcdef1234567890 and api_key=supersecretvalue99')
    ck('bearer redacted', 'Bearer [REDACTED]' in out and 'abcdef' not in out)
    ck('api_key redacted', 'supersecretvalue99' not in out and '[REDACTED]' in out)
    mk = open(os.path.join(ec.FLEET, 'marshal.key')).read().strip()
    out2, _ = ec.redact(f'the key {mk} leaked')
    ck('marshal.key literal redacted', mk not in out2 and '[REDACTED:marshal.key]' in out2)
    pem = '-----BEGIN ' + 'RSA PRIVATE KEY-----\nMIIxyz\n-----END ' + 'RSA PRIVATE KEY-----'
    out3, _ = ec.redact(pem)
    ck('private key block redacted', 'MIIxyz' not in out3)
    out4, _ = ec.redact('commit a1b2c3d4e5f6 normal text sha256: ' + 'a'*64)
    ck('sha256 evidence preserved', 'a'*64 in out4)

    # --- small session export ---
    st = ec.export('bronze-catmint', out=os.path.join(tmp, 'small.md'), stats=True)
    txt = open(os.path.join(tmp, 'small.md'), encoding='utf8').read()
    ck('header format', txt.startswith('DEVIN DESKTOP EXPORT') and 'END OF EXPORT' in txt)
    ck('conversation info', 'CONVERSATION INFORMATION' in txt and 'Session ID: bronze-catmint' in txt)
    ck('user message present', 'USER MESSAGE 1' in txt and 'Hi Good Morning' in txt)
    ck('devin response present', 'DEVIN RESPONSE' in txt)
    ck('chronological separators', txt.count('=' * 64) > 4)
    ck('file inlined', '--- FILE:' in txt and '--- END FILE:' in txt)
    ck('message count matches db', st['messages_total'] == 7)

    # --- budget mode ---
    stb = ec.export('metal-burn', out=os.path.join(tmp, 'bud.md'), stats=True, budget_mb=1)
    bt = open(os.path.join(tmp, 'bud.md'), encoding='utf8').read()
    ck('budget produces stubs', stb.get('stubbed', 0) > 0)
    ck('stub markers present', 'stubbed: clipboard budget reached' in bt)
    ck('budget marker block', 'CLIPBOARD BUDGET REACHED' in bt)
    ck('budget export bounded', len(bt) < 20_000_000, f'{len(bt)//1024}KB')
    ck('all user msgs still present under budget',
       bt.count('USER MESSAGE') >= stb['user'])

    # --- full export ---
    stf = ec.export('metal-burn', out=os.path.join(tmp, 'full.md'), stats=True)
    ft = open(os.path.join(tmp, 'full.md'), encoding='utf8').read()
    ck('full export no stubs', stf.get('stubbed', 0) == 0)
    ck('marshal.key absent from export',
       open(os.path.join(ec.FLEET, 'marshal.key')).read().strip() not in ft)
    ck('redactions recorded', stf.get('redactions', 0) > 0)
    ck('omissions reported', 'OMITTED / UNAVAILABLE FILES' in ft or stf['omitted'] == 0)

    # --- DB untouched (read-only) ---
    import sqlite3
    c = sqlite3.connect('file:' + ec.DB.replace('\\','/') + '?mode=ro&immutable=1', uri=True)
    n1 = c.execute('SELECT COUNT(*) FROM message_nodes').fetchone()[0]
    ec.export('bronze-catmint', stats=True)
    n2 = c.execute('SELECT COUNT(*) FROM message_nodes').fetchone()[0]
    ck('db read-only (count stable)', n1 == n2)

    # --- ordering: user msgs chronological ---
    idx = [ft.find(f'USER MESSAGE {i} ') for i in range(1, min(stf['user'], 20))]
    ck('user msgs in order', all(idx[i] < idx[i+1] for i in range(len(idx)-1) if idx[i] > 0 and idx[i+1] > 0))
finally:
    pass

print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL); sys.exit(1)
