#!/usr/bin/env python3
"""GitHub collaboration bridge tests — Phase 9. Live gh + repo."""
import os, sys, json, subprocess, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import github_audit

FLEET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORT = os.path.join(FLEET, 'ghpub', 'export')
PASS, FAIL = [], []
def ck(n, c, d=''):
    (PASS if c else FAIL).append(n)
    print(('  PASS ' if c else '  FAIL ') + n + (f' [{d}]' if d else ''))
def sh(*a, cwd=None):
    return subprocess.run(a, capture_output=True, text=True, cwd=cwd, timeout=60)

try:
    print('== github collaboration bridge ==')
    # --- export exists and is clean ---
    ck('export exists', os.path.isdir(EXPORT))
    rep = github_audit.scan(EXPORT)
    crit = [f for f in rep['findings'] if f['severity'] == 'CRITICAL']
    high = [f for f in rep['findings'] if f['severity'] == 'HIGH']
    ck('export audit: 0 CRITICAL', len(crit) == 0, str(crit[:3]))
    ck('export audit: 0 HIGH', len(high) == 0, str(high[:3]))
    ck('no denylisted files in export',
       not any(f['pattern'] == 'denylisted_file' for f in rep['findings']))
    ck('README present', os.path.isfile(os.path.join(EXPORT, 'README.md')))
    ck('GITHUB_COLLAB.md present', os.path.isfile(os.path.join(EXPORT, 'GITHUB_COLLAB.md')))
    ck('audit report committed', os.path.isfile(os.path.join(EXPORT, 'GITHUB_SECURITY_AUDIT.json')))

    # --- git state ---
    r = sh('git', 'remote', '-v', cwd=EXPORT)
    ck('origin remote correct', 'NelloGem1/omega-fleet' in r.stdout, r.stdout.strip()[:80])
    r2 = sh('git', 'log', '--oneline', cwd=EXPORT)
    ck('commit history exists', len(r2.stdout.strip().splitlines()) >= 1)
    r3 = sh('git', 'status', '--porcelain', cwd=EXPORT)
    ck('working tree clean', r3.stdout.strip() == '', r3.stdout[:80])

    # --- GitHub repo state ---
    r4 = sh('gh', 'repo', 'view', 'NelloGem1/omega-fleet', '--json',
            'visibility,name,defaultBranchRef,isPrivate')
    d = json.loads(r4.stdout) if r4.returncode == 0 else {}
    ck('repo exists on GitHub', d.get('name') == 'omega-fleet')
    ck('repo is PRIVATE', d.get('visibility') == 'PRIVATE' or d.get('isPrivate') is True)
    ck('default branch main', d.get('defaultBranchRef', {}).get('name') == 'main')

    # remote HEAD matches local
    r5 = sh('git', 'ls-remote', 'origin', 'HEAD', cwd=EXPORT)
    local = sh('git', 'rev-parse', 'HEAD', cwd=EXPORT).stdout.strip()
    ck('remote HEAD == local HEAD', local in r5.stdout)

    # --- branch protection ---
    r6 = sh('gh', 'api', 'repos/NelloGem1/omega-fleet/branches/main/protection')
    if r6.returncode == 0:
        prot = json.loads(r6.stdout)
        ck('branch protection: enforce_admins', prot.get('enforce_admins', {}).get('enabled') is True)
        ck('branch protection: no force push', prot.get('allow_force_pushes', {}).get('enabled') is False)
        ck('branch protection: no deletions', prot.get('allow_deletions', {}).get('enabled') is False)
    else:
        ck('branch protection check', False, r6.stderr[:100])

    # --- secrets never in pushed tree ---
    keyfiles = []
    for r_, _, fs in os.walk(EXPORT):
        for f in fs:
            if f.endswith(('.key', '.pem', '.db', '.sqlite')) or f == 'marshal.key':
                keyfiles.append(os.path.join(r_, f))
    ck('no key/db files in export', len(keyfiles) == 0, str(keyfiles[:3]))
    # spot-check: marshal.key content absent anywhere
    mk = open(os.path.join(FLEET, 'marshal.key')).read().strip()
    found = False
    for r_, _, fs in os.walk(EXPORT):
        for f in fs:
            try:
                if mk and mk in open(os.path.join(r_, f), 'rb').read().decode('utf8', 'ignore'):
                    found = True
            except Exception: pass
    ck('marshal.key value absent from export', not found)

    # --- live fleet untouched ---
    ck('fleet marshal.key still exists locally', os.path.isfile(os.path.join(FLEET, 'marshal.key')))
    ck('publish.py exists', os.path.isfile(os.path.join(FLEET, 'ghpub', 'publish.py')))
    ck('audit tool exists', os.path.isfile(os.path.join(FLEET, 'github_audit.py')))
finally:
    pass
print(f'\n== {len(PASS)} passed, {len(FAIL)} failed ==')
if FAIL: print('FAILURES:', FAIL)
