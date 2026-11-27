#!/usr/bin/env python3
"""COLLAB CORE — research exchange protocol: schema, store, immutable archive.

Every research document must pass validate_doc() — 12 required sections,
claims with unique IDs and evidence classifications. Documents are versioned,
sha256-hashed, and archived as immutable JSON files. Nothing is overwritten.
"""
import os, re, json, time, hashlib, sqlite3, secrets

_REDACT = [
    (re.compile(r'(?i)(api[_-]?key|secret|token|password|passwd|private[_-]?key)'
                r'([\s"\']*[:=][\s"\']*)([^\s"\'&,}\]]{6,})'), r'\1\2[REDACTED]'),
    (re.compile(r'(?i)\bbearer\s+[a-z0-9\-._~+/]+=*'), 'Bearer [REDACTED]'),
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----', re.S),
     '[REDACTED-PRIVATE-KEY]'),
]
def redact_secrets(text):
    """Scrub credential-looking strings before anything is stored/exported."""
    if not isinstance(text, str): return text
    for rx, rep in _REDACT:
        text = rx.sub(rep, text)
    return text

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'research.db')
ARCHIVE = os.path.join(HERE, 'archive')

EVIDENCE_CLASSES = ('VERIFIED FACT', 'SUPPORTED FINDING', 'OBSERVATION',
                    'HYPOTHESIS', 'SPECULATION', 'DISPUTED CLAIM', 'UNKNOWN', 'UNVERIFIED')
AGENTS = ('omega', 'external')          # 'external' = any non-OMEGA agent (ChatGPT etc.)
VERDICTS = ('VERIFIED', 'PARTIALLY VERIFIED', 'SUPPORTED BUT INCOMPLETE',
            'DISPUTED', 'UNVERIFIED', 'INCONCLUSIVE')
STATUSES = ('not_started', 'investigating', 'awaiting_exchange',
            'under_cross_examination', 'awaiting_verification',
            'completed', 'inconclusive', 'failed')

REQUIRED_SECTIONS = ('question', 'objective', 'methodology', 'observations',
                     'evidence', 'sources', 'hypotheses', 'facts',
                     'uncertainties', 'contradictions', 'limitations',
                     'preliminary_conclusion')

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def db():
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row
    c.executescript('''
    CREATE TABLE IF NOT EXISTS researches(
      id TEXT PRIMARY KEY, question TEXT, objective TEXT, status TEXT,
      created REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS documents(
      id TEXT PRIMARY KEY, research_id TEXT, agent TEXT, kind TEXT,
      version INT, doc_json TEXT, sha256 TEXT, ts REAL,
      UNIQUE(research_id, agent, kind, version));
    CREATE TABLE IF NOT EXISTS challenges(
      id TEXT PRIMARY KEY, research_id TEXT, from_agent TEXT, to_doc TEXT,
      claim_id TEXT, reason TEXT, verdict TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS verifications(
      id TEXT PRIMARY KEY, research_id TEXT, claim_id TEXT, method TEXT,
      result TEXT, status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS reports(
      id TEXT PRIMARY KEY, research_id TEXT, version INT, verdict TEXT,
      report_json TEXT, sha256 TEXT, ts REAL,
      UNIQUE(research_id, version));
    CREATE TABLE IF NOT EXISTS audit(
      ts REAL, actor TEXT, action TEXT, detail TEXT);''')
    return c

def audit(actor, action, detail=''):
    with db() as c:
        c.execute('INSERT INTO audit VALUES(?,?,?,?)',
                  (time.time(), actor, action, str(detail)[:800]))

# ---------------- schema validation ----------------
def validate_doc(doc):
    """Returns (ok, errors[]). Strict: all 12 sections, claims well-formed."""
    errs = []
    if not isinstance(doc, dict): return False, ['document is not an object']
    for s in REQUIRED_SECTIONS:
        if s not in doc: errs.append(f'missing section: {s}')
    claims = doc.get('claims')
    if claims is None: claims = []
    if not isinstance(claims, list): errs.append('claims must be a list')
    else:
        ids = set()
        for i, cl in enumerate(claims):
            if not isinstance(cl, dict): errs.append(f'claim {i} not object'); continue
            cid = cl.get('cid') or cl.get('id')
            if not cid: errs.append(f'claim {i} missing cid'); continue
            if cid in ids: errs.append(f'duplicate claim id: {cid}')
            ids.add(cid)
            ec = cl.get('evidence_class')
            if ec and ec not in EVIDENCE_CLASSES:
                errs.append(f'claim {cid}: bad evidence_class {ec!r}')
            if cl.get('evidence_class') in ('VERIFIED FACT', 'SUPPORTED FINDING') \
               and not (cl.get('sources') or cl.get('provenance')):
                errs.append(f'claim {cid}: {cl["evidence_class"]} requires sources/provenance')
    return (not errs), errs

def _new_id(p): return f'{p}-{secrets.token_hex(8)}'

# ---------------- researches ----------------
def create_research(question, objective='', agent='omega'):
    if not question or not question.strip():
        return None, 'empty question'
    rid = _new_id('res')
    with db() as c:
        c.execute('INSERT INTO researches VALUES(?,?,?,?,?,?)',
                  (rid, question.strip()[:2000], objective.strip()[:2000],
                   'investigating', time.time(), time.time()))
    audit(agent, 'research.create', rid)
    return rid, None

def set_status(rid, status, actor='system'):
    if status not in STATUSES: return {'error': f'bad status {status}'}
    with db() as c:
        n = c.execute('UPDATE researches SET status=?,updated=? WHERE id=?',
                      (status, time.time(), rid)).rowcount
    if n: audit(actor, 'research.status', f'{rid} -> {status}')
    return {'ok': bool(n)}

def get_research(rid):
    with db() as c:
        r = c.execute('SELECT * FROM researches WHERE id=?', (rid,)).fetchone()
    return dict(r) if r else None

def list_researches():
    with db() as c:
        return [dict(r) for r in c.execute(
            'SELECT * FROM researches ORDER BY updated DESC LIMIT 100')]

# ---------------- documents (versioned, immutable) ----------------
def next_version(rid, agent, kind):
    with db() as c:
        r = c.execute('SELECT COALESCE(MAX(version),0) v FROM documents '
                      'WHERE research_id=? AND agent=? AND kind=?',
                      (rid, agent, kind)).fetchone()
    return (r['v'] if isinstance(r, dict) else r[0]) + 1

def store_doc(rid, agent, kind, doc, actor='system'):
    """Validate + store a document version. kind: findings|challenge|verification|report.
    Original versions are NEVER overwritten — version increments."""
    if agent not in AGENTS: return {'error': f'agent must be one of {AGENTS}'}
    if kind not in ('findings', 'challenge', 'verification', 'report'):
        return {'error': 'bad kind'}
    ok, errs = validate_doc(doc)
    if not ok: return {'error': 'schema validation failed', 'errors': errs}
    # normalize claims: ensure cid + evidence_class present
    for cl in doc.get('claims') or []:
        cl.setdefault('cid', cl.get('id'))
        cl.setdefault('evidence_class', 'UNVERIFIED')
    blob = redact_secrets(json.dumps(doc, sort_keys=True, ensure_ascii=False))
    doc = json.loads(blob)   # store the redacted form
    ver = next_version(rid, agent, kind)
    did = _new_id('doc')
    h = sha(blob)
    with db() as c:
        c.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?,?)',
                  (did, rid, agent, kind, ver, blob, h, time.time()))
    # immutable archive file — never overwritten (version in name)
    os.makedirs(ARCHIVE, exist_ok=True)
    fn = os.path.join(ARCHIVE, f'{rid}_{agent}_{kind}_v{ver}_{h[:12]}.json')
    with open(fn, 'w', encoding='utf-8') as f:
        json.dump({'document_id': did, 'research_id': rid, 'agent': agent,
                   'kind': kind, 'version': ver, 'sha256': h, 'doc': doc},
                  f, indent=1, ensure_ascii=False)
    audit(actor, 'doc.store', f'{did} v{ver} {agent}/{kind} sha={h[:12]}')
    return {'document_id': did, 'version': ver, 'sha256': h, 'archive': fn}

def get_docs(rid, agent=None, kind=None):
    sql = 'SELECT * FROM documents WHERE research_id=?'
    args = [rid]
    if agent: sql += ' AND agent=?'; args.append(agent)
    if kind: sql += ' AND kind=?'; args.append(kind)
    sql += ' ORDER BY agent,kind,version'
    with db() as c:
        out = []
        for r in c.execute(sql, args):
            d = dict(r); d['doc'] = json.loads(d['doc_json']); del d['doc_json']
            out.append(d)
        return out

def all_claims(rid):
    """Flatten claims across all findings docs -> [{claim, agent, doc_id, kind}]."""
    out = []
    for d in get_docs(rid, kind='findings'):
        for cl in d['doc'].get('claims') or []:
            out.append({'claim': cl, 'agent': d['agent'], 'doc_id': d['id'],
                        'doc_version': d['version']})
    return out

# ---------------- challenges / verifications / reports ----------------
def add_challenge(rid, from_agent, to_doc, claim_id, reason, verdict, actor='system'):
    if verdict not in ('agree', 'disagree', 'partial'):
        return {'error': 'verdict must be agree|disagree|partial'}
    cid = _new_id('chl')
    with db() as c:
        c.execute('INSERT INTO challenges VALUES(?,?,?,?,?,?,?,?)',
                  (cid, rid, from_agent, to_doc, claim_id, reason[:2000], verdict, time.time()))
    audit(actor, 'challenge', f'{cid} {from_agent}->{to_doc} {claim_id}={verdict}')
    return {'challenge_id': cid}

def list_challenges(rid):
    with db() as c:
        return [dict(r) for r in c.execute(
            'SELECT * FROM challenges WHERE research_id=? ORDER BY ts', (rid,))]

def add_verification(rid, claim_id, method, result, status, actor='system'):
    if status not in ('VERIFIED', 'SUPPORTED', 'UNVERIFIED', 'DISPUTED', 'UNAVAILABLE'):
        return {'error': 'bad verification status'}
    vid = _new_id('ver')
    with db() as c:
        c.execute('INSERT INTO verifications VALUES(?,?,?,?,?,?,?)',
                  (vid, rid, claim_id, method[:500], str(result)[:4000], status, time.time()))
    audit(actor, 'verify', f'{vid} {claim_id}={status}')
    return {'verification_id': vid}

def list_verifications(rid):
    with db() as c:
        return [dict(r) for r in c.execute(
            'SELECT * FROM verifications WHERE research_id=? ORDER BY ts', (rid,))]

def next_report_version(rid):
    with db() as c:
        r = c.execute('SELECT COALESCE(MAX(version),0) v FROM reports WHERE research_id=?',
                      (rid,)).fetchone()
    return (r['v'] if isinstance(r, dict) else r[0]) + 1

def store_report(rid, report, verdict, actor='system'):
    if verdict not in VERDICTS: return {'error': f'verdict must be one of {VERDICTS}'}
    ver = next_report_version(rid)
    rid_ = _new_id('rep')
    blob = json.dumps(report, sort_keys=True, ensure_ascii=False)
    h = sha(blob)
    with db() as c:
        c.execute('INSERT INTO reports VALUES(?,?,?,?,?,?,?)',
                  (rid_, rid, ver, verdict, blob, h, time.time()))
    os.makedirs(ARCHIVE, exist_ok=True)
    fn = os.path.join(ARCHIVE, f'{rid}_joint_report_v{ver}_{h[:12]}.json')
    with open(fn, 'w', encoding='utf-8') as f:
        f.write(blob)
    audit(actor, 'report', f'{rid_} v{ver} verdict={verdict}')
    return {'report_id': rid_, 'version': ver, 'sha256': h, 'verdict': verdict}

def get_reports(rid):
    with db() as c:
        out = []
        for r in c.execute('SELECT * FROM reports WHERE research_id=? ORDER BY version', (rid,)):
            d = dict(r); d['report'] = json.loads(d['report_json']); del d['report_json']
            out.append(d)
        return out

def audit_log(limit=200):
    with db() as c:
        return [dict(r) for r in c.execute(
            'SELECT * FROM audit ORDER BY ts DESC LIMIT ?', (limit,))]
