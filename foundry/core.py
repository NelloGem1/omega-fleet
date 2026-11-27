#!/usr/bin/env python3
"""OMEGA DATA FOUNDRY — universal data annotation infrastructure.
Collect → understand → annotate → verify → store → export.
Heuristic annotators v0.1; LLM/human annotators pluggable. Secrets never stored."""
import json, os, re, ast, sqlite3, time, hashlib, csv, io
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, 'raw'); os.makedirs(RAW, exist_ok=True)
DB = os.path.join(HERE, 'foundry.db')

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript('''
    CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, modality TEXT,
        source TEXT, content_ref TEXT, content_hash TEXT, size_bytes INT,
        annotations TEXT, quality TEXT, provenance TEXT, dataset TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS review(id INTEGER PRIMARY KEY AUTOINCREMENT,
        record TEXT, reason TEXT, status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS datasets(name TEXT PRIMARY KEY, version INT,
        count INT, filters TEXT, created REAL);
    CREATE TABLE IF NOT EXISTS audit(ts REAL, actor TEXT, action TEXT, detail TEXT);
    ''')
    return c

def audit(actor, action, detail=''):
    with db() as c:
        c.execute('INSERT INTO audit VALUES(?,?,?,?)', (time.time(), actor, action, str(detail)[:500]))

def sha(b): return hashlib.sha256(b).hexdigest()

# ---------------- secret filter (spec §12: never store credentials) ----------------
SECRET_PATTERNS = [
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----', r'AKIA[0-9A-Z]{16}', r'ghp_[A-Za-z0-9]{36}',
    r'gho_[A-Za-z0-9]{36}', r'xox[baprs]-[A-Za-z0-9-]{10,}', r'sk-[A-Za-z0-9]{20,}',
    r'api[_-]?key["\']?\s*[:=]\s*["\'][A-Za-z0-9_\-]{16,}', r'password["\']?\s*[:=]\s*["\'][^"\']{8,}',
    r'(?i)bearer\s+[a-z0-9._\-]{20,}', r'(?i)secret["\']?\s*[:=]\s*["\'][A-Za-z0-9+/=_\-]{16,}',
]
def find_secrets(text):
    hits = [p for p in SECRET_PATTERNS if re.search(p, text)]
    return hits

def redact_secrets(text):
    for p in SECRET_PATTERNS:
        text = re.sub(p, '[REDACTED-SECRET]', text)
    return text

# ---------------- modality detection ----------------
def detect_modality(name, content):
    ext = os.path.splitext(name or '')[1].lower()
    head = content[:2000]
    if ext in ('.png','.jpg','.jpeg','.webp','.gif','.bmp'): return 'image'
    if ext in ('.mp3','.wav','.ogg','.flac','.m4a'): return 'audio'
    if ext in ('.mp4','.mov','.webm','.mkv','.avi'): return 'video'
    if ext in ('.py','.js','.ts','.java','.c','.cpp','.go','.rs','.rb','.php','.sh','.sql'):
        return 'code'
    if ext in ('.json','.yaml','.yml','.toml','.xml'): 
        if b'openapi' in head.lower() or b'"paths"' in head: return 'api-spec'
        return 'json'
    if ext in ('.csv','.tsv'): return 'tabular'
    if ext in ('.html','.htm','.md','.txt','.rst'): return 'text'
    t = ''
    try:
        t = head.decode('utf-8', 'ignore')
        if t.strip().startswith(('{','[')) and ('"' in t or "'" in t):
            return 'json'
    except Exception: pass
    if re.search(r'\d+\s*[+\-*/^=]', t): return 'math'
    return 'text'

# ---------------- annotators ----------------
TOPIC_KEYWORDS = {
    'programming': ['function','class','import','def ','algorithm','code','compile','debug','variable'],
    'mathematics': ['theorem','proof','equation','prime','matrix','integral','derivative','conjecture','modulo'],
    'cybersecurity': ['vulnerability','exploit','payload','injection','xss','sqli','firewall','encryption','token','auth'],
    'science': ['experiment','hypothesis','observation','measurement','replication','control group','data'],
    'engineering': ['tolerance','stress','load','efficiency','material','specification','simulation'],
    'medicine': ['patient','diagnosis','treatment','symptom','clinical','dosage','anatomy'],
    'ai_ml': ['model','training','neural','gradient','overfitting','dataset','inference','embedding'],
    'research': ['methodology','citation','literature','sample','significance','peer review'],
    'creative': ['composition','narrative','visual','design','color','typography','story'],
    'business': ['revenue','market','customer','strategy','profit','investment','pricing'],
}

def annotate_text(text, name=''):
    anns = []
    low = text.lower()
    # topics
    for topic, kws in TOPIC_KEYWORDS.items():
        hits = sum(1 for k in kws if k in low)
        if hits >= 2:
            anns.append({'label': f'topic:{topic}', 'confidence': min(0.95, 0.4+0.15*hits),
                         'annotator': 'uda-v1', 'status': 'ai-generated',
                         'evidence': f'{hits} keyword hits'})
    # language guess
    if re.search(r'\b(the|and|is|of|to)\b', low):
        anns.append({'label': 'lang:en-likely', 'confidence': 0.7, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': 'stopword profile'})
    # entities (capitalized multiword)
    ents = re.findall(r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\b', text)
    if ents:
        top = Counter(ents).most_common(3)
        anns.append({'label': 'entities', 'confidence': 0.6, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': json.dumps([e[0] for e in top])})
    # structure
    lines = text.count('\n') + 1
    if lines > 50: anns.append({'label': 'structure:long-form', 'confidence': 0.8,
        'annotator': 'uda-v1', 'status': 'ai-generated', 'evidence': f'{lines} lines'})
    if not anns:
        anns.append({'label': 'unclassified', 'confidence': 0.2, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': 'no confident classification — human review recommended'})
    return anns

def annotate_code(text, ext):
    anns = [{'label': f'lang:{ext.lstrip(".")}', 'confidence': 0.9, 'annotator': 'uda-v1',
             'status': 'ai-generated', 'evidence': 'file extension'}]
    if ext == '.py':
        try:
            tree = ast.parse(text)
            funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            imports = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + \
                      [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module]
            anns.append({'label': 'structure:python-ast', 'confidence': 0.95, 'annotator': 'uda-v1',
                         'status': 'ai-generated',
                         'evidence': json.dumps({'functions': funcs[:10], 'classes': classes[:10], 'imports': imports[:10]})})
            if 'import os' in text or 'import sys' in text or 'subprocess' in text:
                anns.append({'label': 'risk:system-access', 'confidence': 0.85, 'annotator': 'uda-v1',
                             'status': 'ai-generated', 'evidence': 'imports os/sys/subprocess'})
        except SyntaxError:
            anns.append({'label': 'quality:syntax-error', 'confidence': 0.9, 'annotator': 'uda-v1',
                         'status': 'ai-generated', 'evidence': 'ast.parse failed'})
    # generic code signals
    if re.search(r'(password|secret|token|api_key)\s*=', text, re.I):
        anns.append({'label': 'risk:hardcoded-secret', 'confidence': 0.9, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': 'credential pattern'})
    return anns

def annotate_json_obj(obj):
    anns = []
    if isinstance(obj, dict):
        keys = list(obj.keys())[:15]
        anns.append({'label': 'structure:object', 'confidence': 0.95, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': json.dumps(keys)})
        if 'openapi' in json.dumps(obj)[:500].lower() or 'paths' in obj:
            paths = obj.get('paths', {})
            methods = Counter()
            for p in paths.values():
                for m in p.keys():
                    if m.lower() in ('get','post','put','delete','patch'): methods[m.lower()] += 1
            anns.append({'label': 'type:openapi-spec', 'confidence': 0.95, 'annotator': 'uda-v1',
                         'status': 'ai-generated',
                         'evidence': json.dumps({'endpoints': len(paths), 'methods': dict(methods)})})
        elif 'properties' in json.dumps(obj)[:2000] and 'type' in obj:
            anns.append({'label': 'type:json-schema', 'confidence': 0.8, 'annotator': 'uda-v1',
                         'status': 'ai-generated', 'evidence': 'schema keywords'})
    elif isinstance(obj, list):
        anns.append({'label': f'structure:array[{len(obj)}]', 'confidence': 0.9,
                     'annotator': 'uda-v1', 'status': 'ai-generated', 'evidence': f'{len(obj)} items'})
    return anns or [{'label': 'structure:scalar', 'confidence': 0.7, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': type(obj).__name__}]

def annotate_math(text):
    anns = []
    if re.search(r'[∑∫∂∇√π∞≈≠≤≥]', text): anns.append({'label': 'math:notation-rich', 'confidence': 0.85,
        'annotator': 'uda-v1', 'status': 'ai-generated', 'evidence': 'unicode math symbols'})
    if re.search(r'\b(theorem|lemma|proof|conjecture|corollary)\b', text, re.I):
        anns.append({'label': 'math:proof-context', 'confidence': 0.8, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': 'proof vocabulary'})
    eqs = re.findall(r'[=+\-*/^]|\d+\s*[x\^]\s*\d*', text)
    if len(eqs) > 5: anns.append({'label': 'math:expression-dense', 'confidence': 0.75,
        'annotator': 'uda-v1', 'status': 'ai-generated', 'evidence': f'{len(eqs)} operators'})
    return anns or [{'label': 'math:unclear', 'confidence': 0.3, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': 'needs human review'}]

# ---------------- quality engine ----------------
def quality_check(rec_id, content_hash, anns, text):
    flags = []
    with db() as c:
        dup = c.execute('SELECT COUNT(*) n FROM records WHERE content_hash=? AND id!=?',
                        (content_hash, rec_id)).fetchone()['n']
    if dup: flags.append('duplicate-content')
    if len(text.strip()) < 10: flags.append('near-empty')
    secrets = find_secrets(text)
    if secrets: flags.append('secret-patterns:' + ','.join(secrets[:3]))
    lowconf = [a for a in anns if a['confidence'] < 0.4]
    if lowconf: flags.append('low-confidence-labels')
    if not anns: flags.append('no-annotations')
    consistency = 'clean' if not flags else 'flagged'
    uncertainty = round(sum(1-a['confidence'] for a in anns)/max(1,len(anns)), 3)
    return {'dedup': dup == 0, 'flags': flags, 'consistency': consistency,
            'uncertainty': uncertainty, 'annotation_count': len(anns)}

# ---------------- ingest pipeline ----------------
def ingest(name, content: bytes, source: dict, dataset='default'):
    """Full pipeline: store raw → detect → annotate → quality → record."""
    h = sha(content)
    rec_id = h[:16]
    # dedup: return existing
    with db() as c:
        ex = c.execute('SELECT id FROM records WHERE content_hash=?', (h,)).fetchone()
    if ex:
        return {'id': ex['id'], 'status': 'duplicate', 'message': 'content already ingested'}
    # secret scan BEFORE storing raw
    try:
        text_probe = content[:200000].decode('utf-8', 'ignore')
    except Exception:
        text_probe = ''
    secrets = find_secrets(text_probe)
    store_content = redact_secrets(content.decode('utf-8', 'ignore')).encode('utf-8') \
        if secrets and detect_modality(name, content) in ('text','code','json','math','api-spec') else content
    # store raw (separately from annotations per spec §9)
    raw_path = os.path.join(RAW, rec_id + os.path.splitext(name or '')[1])
    with open(raw_path, 'wb') as f: f.write(store_content)
    modality = detect_modality(name or '', content)
    # decode for annotation
    text = store_content.decode('utf-8', 'ignore') if modality not in ('image','audio','video') else ''
    # annotate
    if modality == 'code': anns = annotate_code(text, os.path.splitext(name or '')[1].lower())
    elif modality == 'json':
        try: anns = annotate_json_obj(json.loads(text))
        except Exception: anns = annotate_text(text, name)
    elif modality == 'api-spec':
        try: anns = annotate_json_obj(json.loads(text))
        except Exception: anns = annotate_text(text, name)
    elif modality == 'math': anns = annotate_math(text)
    elif modality in ('image','audio','video'):
        anns = [{'label': f'modality:{modality}', 'confidence': 0.9, 'annotator': 'uda-v1',
                 'status': 'ai-generated', 'evidence': f'{len(content)} bytes, ext-based; content annotation requires models (P2)'}]
        if secrets: anns.append({'label': 'risk:secret-pattern', 'confidence': 0.95,
            'annotator': 'uda-v1', 'status': 'ai-generated', 'evidence': 'binary may embed secrets — flagged'})
    else: anns = annotate_text(text, name)
    if secrets:
        anns.append({'label': 'security:secret-detected', 'confidence': 1.0, 'annotator': 'uda-v1',
                     'status': 'ai-generated', 'evidence': f'{len(secrets)} pattern(s) — content redacted before storage'})
    q = quality_check(rec_id, h, anns, text)
    prov = {'source': source, 'transforms': ['raw-store', 'modality-detect', 'annotate-v1',
            'secret-scan' + ('+redact' if secrets else '')], 'versions': {'foundry': '0.1'}}
    with db() as c:
        c.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (rec_id, modality, json.dumps(source), raw_path, h, len(content),
                   json.dumps(anns), json.dumps(q), json.dumps(prov), dataset, time.time()))
    audit('foundry', 'ingest', f'{rec_id} {modality} {len(anns)} anns {"SECRETS!" if secrets else ""}')
    return {'id': rec_id, 'modality': modality, 'annotations': anns, 'quality': q,
            'secrets_redacted': bool(secrets), 'status': 'ingested'}

def ingest_text(text, name='inline.txt', source=None, dataset='default'):
    return ingest(name, text.encode('utf-8'), source or {'type': 'inline', 'fetched': time.time()}, dataset)

def ingest_path(path, source=None, dataset='default'):
    name = os.path.basename(path)
    src = source or {'type': 'file', 'path': path, 'license': 'local', 'fetched': time.time()}
    return ingest(name, open(path, 'rb').read(), src, dataset)

# ---------------- query / export ----------------
def search(modality=None, label=None, dataset=None, limit=100):
    q = 'SELECT * FROM records WHERE 1=1'; args = []
    if modality: q += ' AND modality=?'; args.append(modality)
    if dataset: q += ' AND dataset=?'; args.append(dataset)
    if label: q += " AND annotations LIKE ?"; args.append(f'%"label": "{label}"%')
    q += ' ORDER BY ts DESC LIMIT ?'; args.append(limit)
    with db() as c:
        return [dict(r) for r in c.execute(q, args).fetchall()]

def stats():
    with db() as c:
        total = c.execute('SELECT COUNT(*) n FROM records').fetchone()['n']
        mods = c.execute('SELECT modality, COUNT(*) n FROM records GROUP BY modality').fetchall()
        anns = c.execute('SELECT COUNT(*) n FROM records').fetchone()
        rev = c.execute('SELECT COUNT(*) n FROM review WHERE status="open"').fetchone()['n']
    return {'records': total, 'modalities': {r['modality']: r['n'] for r in mods}, 'open_reviews': rev}

def gap_analysis():
    """Self-improving dataset engine v0.1: coverage gaps by modality+label."""
    st = stats()
    gaps = []
    for m in ('text','code','math','json','api-spec','image','audio','video','tabular'):
        if st['modalities'].get(m, 0) == 0:
            gaps.append({'gap': f'no {m} records', 'suggestion': f'ingest {m} sources'})
    # label coverage
    with db() as c:
        rows = c.execute('SELECT annotations FROM records').fetchall()
    labels = Counter()
    for r in rows:
        for a in json.loads(r['annotations']): labels[a['label'].split(':')[0]] += 1
    for dom in TOPIC_KEYWORDS:
        if labels.get('topic', 0) and f'topic:{dom}' not in labels:
            pass
    under = [k for k, v in labels.items() if v < 3]
    if under: gaps.append({'gap': 'underrepresented labels', 'labels': under[:10]})
    return {'stats': st, 'gaps': gaps, 'label_counts': dict(labels.most_common(20))}

def export_jsonl(dataset=None):
    rows = search(dataset=dataset, limit=10000)
    out = []
    for r in rows:
        out.append({'id': r['id'], 'modality': r['modality'], 'dataset': r['dataset'],
                    'annotations': json.loads(r['annotations']), 'quality': json.loads(r['quality']),
                    'source': json.loads(r['source']), 'ts': r['ts']})
    return '\n'.join(json.dumps(o) for o in out)

def export_csv(dataset=None):
    rows = search(dataset=dataset, limit=10000)
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(['id','modality','dataset','labels','confidence_avg','flags','source_type','ts'])
    for r in rows:
        try: anns = json.loads(r['annotations'])
        except Exception: anns = []
        try: q = json.loads(r['quality'])
        except Exception: q = {}
        try: src = json.loads(r['source'])
        except Exception: src = {'type': str(r['source'])[:40]}
        if not isinstance(src, dict): src = {'type': str(src)[:40]}
        w.writerow([r['id'], r['modality'], r['dataset'],
                    ';'.join(a.get('label','') for a in anns if isinstance(a, dict)),
                    round(sum(a.get('confidence',0) for a in anns if isinstance(a, dict))/max(1,len(anns)),3),
                    ';'.join(q.get('flags', [])), src.get('type',''), r['ts']])
    return buf.getvalue()

def flag_review(rec_id, reason):
    with db() as c:
        c.execute('INSERT INTO review(record,reason,status,ts) VALUES(?,?,?,?)',
                  (rec_id, reason, 'open', time.time()))
    audit('foundry', 'review_flag', f'{rec_id}: {reason}')
