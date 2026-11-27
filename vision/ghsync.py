#!/usr/bin/env python3
"""GHSYNC — optional GitHub evidence synchronization.

Builds a sanitized evidence bundle (NO secrets — allowlist fields only),
then uploads ONLY if a least-privilege credential is configured via env:
  GITHUB_TOKEN  — fine-grained PAT, contents:write on the target repo only
  GITHUB_REPO   — owner/name
Otherwise returns UNAVAILABLE honestly. Never uploads marshal.key or secrets.
"""
import os, sys, json, time, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DB = os.path.join(HERE, 'vision.db')
OUT = os.path.join(HERE, 'gh_out')
MAX_BUNDLE = 2_000_000   # 2 MB cap

def _sha(b): return hashlib.sha256(b).hexdigest()

def collect_evidence():
    """Gather allowlisted evidence — explicitly excludes any credential fields."""
    import sqlite3
    ev = {'generated_ts': time.time(), 'service': 'omega-vision', 'items': {}}
    c = sqlite3.connect(DB, timeout=5); c.row_factory = sqlite3.Row
    try:
        ev['items']['experiments'] = [dict(r) for r in c.execute(
            "SELECT id, backend, prompt, seed, status, created_ts FROM experiments LIMIT 200")]
        ev['items']['sweeps'] = [dict(r) for r in c.execute(
            "SELECT id, name, status, created_ts, finished_ts FROM sweeps LIMIT 100")]
        try:
            ev['items']['auth_requests'] = [
                {k: r[k] for k in ('id','agent','operation','status','created_ts','decided_ts')}
                for r in c.execute("SELECT * FROM auth_requests LIMIT 100")]
        except Exception: pass
    except Exception as e:
        ev['items']['error'] = str(e)[:200]
    finally: c.close()
    # scan generated images for hashes (metadata only)
    import glob
    imgs = []
    for p in glob.glob(os.path.join(HERE, 'image_dataset', 'generated', '*'))[:100]:
        try:
            st = os.stat(p)
            if st.st_size < MAX_BUNDLE:
                imgs.append({'file': os.path.basename(p), 'bytes': st.st_size,
                             'sha256': _sha(open(p,'rb').read())})
        except Exception: pass
    ev['items']['images'] = imgs
    # SECRET GUARD: scan serialized bundle for known secret patterns
    blob = json.dumps(ev)
    for bad in ('marshal.key', 'GITHUB_TOKEN', 'PRIVATE KEY', 'api_key', 'password'):
        if bad.lower() in blob.lower():
            return {'error': 'secret-pattern detected in bundle — aborted', 'pattern': bad}
    return ev

def build_bundle(params=None):
    params = params or {}
    ev = collect_evidence()
    if 'error' in ev: return ev
    os.makedirs(OUT, exist_ok=True)
    ts = time.strftime('%Y%m%d_%H%M%S')
    fn = os.path.join(OUT, f'evidence_{ts}.json')
    data = json.dumps(ev, indent=1, default=str).encode()
    if len(data) > MAX_BUNDLE:
        return {'error': f'bundle {len(data)}B exceeds {MAX_BUNDLE}B cap'}
    open(fn, 'wb').write(data)
    return {'ok': True, 'bundle': fn, 'bytes': len(data), 'sha256': _sha(data),
            'items': {k: (len(v) if isinstance(v, list) else 'ok') for k,v in ev['items'].items()}}

def _upload(bundle_path, repo, token, message):
    """Least-privilege upload via GitHub contents API (single evidence file)."""
    import base64, urllib.request
    data = open(bundle_path,'rb').read()
    name = os.path.basename(bundle_path)
    body = json.dumps({'message': message, 'content': base64.b64encode(data).decode(),
                       'branch': 'main'}).encode()
    req = urllib.request.Request(
        f'https://api.github.com/repos/{repo}/contents/evidence/{name}',
        data=body, method='PUT',
        headers={'Authorization': f'token {token}', 'Accept': 'application/vnd.github+json',
                 'User-Agent': 'omega-vision'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return {'ok': r.status in (200,201), 'status': r.status,
                    'url': json.loads(r.read()).get('content',{}).get('html_url')}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:300]}

def sync_evidence(params=None):
    """Entry point for approved github_sync operation."""
    params = params or {}
    b = build_bundle(params)
    if not b.get('ok'): return b
    repo = os.environ.get('GITHUB_REPO', params.get('repo',''))
    token = os.environ.get('GITHUB_TOKEN', '')
    if not (repo and token):
        return {'ok': False, 'status': 'UNAVAILABLE',
                'reason': 'no least-privilege GitHub credential configured '
                          '(set GITHUB_TOKEN + GITHUB_REPO env; marshal.key is never used)',
                'bundle': b}
    up = _upload(b['bundle'], repo, token,
                 params.get('message', f'omega vision evidence {time.strftime("%Y-%m-%d")}'))
    return {'ok': up.get('ok'), 'upload': up, 'bundle': b}
