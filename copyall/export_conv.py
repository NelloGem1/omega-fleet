#!/usr/bin/env python3
"""OMEGA COPY ALL — Devin Desktop conversation exporter.

Reads Devin's local session store (sessions.db, READ-ONLY) and produces a
ChatGPT-ready export: full chronological conversation, tool executions,
file references with contents, secret redaction, honest omission report.

Usage:
  python export_conv.py [--session latest|<id>] [--format md|txt]
                        [--out FILE] [--no-files] [--max-file-kb N]
                        [--stats]

Never modifies sessions.db (opened immutable). Never prints secrets.
"""
import os, sys, re, json, sqlite3, argparse, time, hashlib

CLI_DIR = os.path.expandvars(r'%APPDATA%\devin\cli')
DB = os.path.join(CLI_DIR, 'sessions.db')
FLEET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEPARATOR = '=' * 64

# ---------- secret redaction ----------
_SECRET_RES = [
    (re.compile(r'(?i)(api[_-]?key|apikey|secret[_-]?key|access[_-]?token|auth[_-]?token|'
                r'refresh[_-]?token|password|passwd|pwd|private[_-]?key|client[_-]?secret)'
                r'([\s"\']*[:=][\s"\']*)([^\s"\'&,}\]]{6,})'), r'\1\2[REDACTED]'),
    (re.compile(r'(?i)\bbearer\s+[a-z0-9\-._~+/]+=*'), 'Bearer [REDACTED]'),
    (re.compile(r'\b(sk|pk|ghp|gho|ghu|ghs|ghr|xox[baprs]|glpat|hf|AKIA)[-_][a-zA-Z0-9]{12,}\b'),
     '[REDACTED-TOKEN]'),
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----', re.S),
     '[REDACTED-PRIVATE-KEY]'),
]
_LIVE_SECRETS = []   # literal secret values loaded from known files

def _load_live_secrets():
    """Load actual secret VALUES from fleet key files so literal occurrences
    inside pasted logs are redacted too."""
    global _LIVE_SECRETS
    for p in (os.path.join(FLEET, 'marshal.key'),):
        try:
            v = open(p, encoding='utf-8', errors='replace').read().strip()
            if len(v) >= 8: _LIVE_SECRETS.append(v)
        except Exception: pass

def redact(text):
    if not text: return text, 0
    n = 0
    for v in _LIVE_SECRETS:
        if v in text:
            text = text.replace(v, '[REDACTED:marshal.key]'); n += text.count('[REDACTED')
    for rx, rep in _SECRET_RES:
        text, k = rx.subn(rep, text)
        n += k
    return text, n

# ---------- db ----------
def _connect():
    if not os.path.isfile(DB):
        raise SystemExit(f'sessions.db not found at {DB}')
    uri = 'file:' + DB.replace('\\', '/') + '?mode=ro&immutable=1'
    c = sqlite3.connect(uri, uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c

def list_sessions(c):
    return [dict(r) for r in c.execute(
        'SELECT id,title,working_directory,created_at,last_activity_at FROM sessions '
        'ORDER BY last_activity_at DESC')]

def pick_session(c, sid):
    if sid and sid != 'latest':
        r = c.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
        if not r: raise SystemExit(f'no session {sid}')
        return dict(r)
    r = c.execute('SELECT * FROM sessions ORDER BY last_activity_at DESC LIMIT 1').fetchone()
    if not r: raise SystemExit('no sessions found')
    return dict(r)

def load_messages(c, sid):
    """All message nodes for session, chronological by insertion order,
    deduped by message_id."""
    rows = c.execute(
        'SELECT row_id,node_id,parent_node_id,chat_message,created_at,metadata '
        'FROM message_nodes WHERE session_id=? ORDER BY row_id', (sid,)).fetchall()
    seen, out = set(), []
    for r in rows:
        try: m = json.loads(r['chat_message'])
        except Exception: continue
        mid = m.get('message_id') or f"{r['node_id']}"
        if mid in seen: continue
        seen.add(mid)
        m['_ts'] = r['created_at']; m['_node'] = r['node_id']
        out.append(m)
    return out

# ---------- file references ----------
_PATH_RX = re.compile(r'''(?:[A-Za-z]:\\[^\s"'`<>|*?]+|/[\w.\-]+(?:/[\w.\-~]+)+|\b(?:fleet|tests|vision|cinema|mesh|capture|inner_fire|copyall)[\\/][\w.\-\\/]+)''')

def find_file_refs(messages, max_file_kb):
    """Unique existing-file paths referenced in messages."""
    refs, seen = [], set()
    fleet_abs = FLEET.replace('/', '\\')
    for m in messages:
        text = m.get('content') or ''
        for tc in m.get('tool_calls') or []:
            text += '\n' + json.dumps(tc.get('arguments', {}))
        for mt in _PATH_RX.finditer(text):
            raw = mt.group(0).rstrip('.,;:)]}\'"')
            cands = []
            if re.match(r'^[A-Za-z]:\\', raw): cands.append(raw)
            elif raw.startswith('/'): cands.append(raw.replace('/', '\\', 1) if len(raw) > 2 and raw[2] == ':' else raw)
            else:
                cands.append(os.path.join(fleet_abs, raw.replace('/', '\\')))
                cands.append(os.path.join(os.getcwd(), raw.replace('/', '\\')))
            for p in cands:
                p = os.path.normpath(p)
                if p in seen: continue
                seen.add(p)
                if os.path.isfile(p):
                    refs.append(p)
                break
    return refs

def collect_files(refs, max_file_kb, budget):
    """Read file contents with caps. Returns (sections, stats, omissions)."""
    sections, omissions, total = [], [], 0
    max_bytes = max_file_kb * 1024
    for p in refs:
        try:
            sz = os.path.getsize(p)
            if sz > max_bytes:
                omissions.append(f'{p} ({sz//1024}KB > {max_file_kb}KB cap) — available on disk, not inlined')
                continue
            if total + sz > budget:
                omissions.append(f'{p} — skipped: export file-content budget reached')
                continue
            raw = open(p, 'rb').read()
            if b'\x00' in raw[:8000]:
                omissions.append(f'{p} — binary file, not inlined')
                continue
            txt, nred = redact(raw.decode('utf-8', errors='replace'))
            total += len(txt.encode('utf-8', 'replace'))
            sections.append((p, txt, nred))
        except Exception as e:
            omissions.append(f'{p} — unreadable: {e}')
    return sections, omissions, total

# ---------- rendering ----------
def _ts(ts):
    try: return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
    except Exception: return str(ts)

TOOL_CAP = 20000        # tool results/args: bulk of export volume
FIELD_CAP = 262144      # user/assistant fields

def render(sess, messages, file_sections, omissions, redactions, fmt, budget=None):
    """budget: max chars for message body. Beyond it, non-user messages become
    explicit one-line stubs (user messages always render — they're the actual
    request and are small). Chronological positions preserved; nothing
    silently dropped."""
    L = []
    title = sess.get('title') or sess['id']
    L.append('DEVIN DESKTOP EXPORT')
    L.append(SEPARATOR)
    L.append('CONVERSATION INFORMATION')
    L.append(f'- Session ID: {sess["id"]}')
    L.append(f'- Title: {title}')
    L.append(f'- Working directory: {sess.get("working_directory","")}')
    L.append(f'- Export timestamp: {time.strftime("%Y-%m-%d %H:%M:%S")}')
    L.append(f'- Message count: {len(messages)}')
    L.append(f'- File count: {len(file_sections)} inlined, {len(omissions)} omitted/unavailable')
    L.append(f'- Secret redactions applied: {redactions}')
    L.append('')
    um = dm = tm = 0
    stubbed = 0
    body_chars = 0
    for i, m in enumerate(messages, 1):
        role = m.get('role', '?')
        over = budget is not None and body_chars > budget
        if over and role != 'user':
            stubbed += 1
            ts = _ts(m.get('_ts', 0))
            L.append(f'[{role.upper()} MESSAGE {i} — {ts} — stubbed: clipboard budget reached]')
            L.append('')
            continue
        ts = _ts(m.get('_ts', 0))
        content, nr = redact(m.get('content') or '')
        redactions += nr
        cap = TOOL_CAP if role == 'tool' else FIELD_CAP
        if len(content) > cap:
            content = content[:cap] + \
                f'\n[TRUNCATED: field was {len(m.get("content") or "")} chars — full content in session store]'
        tcs = m.get('tool_calls') or []
        if role == 'user':
            um += 1
            L.append(f'USER MESSAGE {um}  [{ts}]')
        elif role == 'assistant':
            dm += 1
            L.append(f'DEVIN RESPONSE {dm}  [{ts}]')
        elif role == 'tool':
            tm += 1
            L.append(f'TOOL RESULT {tm}  [{ts}]')
        else:
            L.append(f'{role.upper()} MESSAGE {i}  [{ts}]')
        pieces = []
        if content.strip():
            pieces.append(content)
        for tc in tcs:
            name = tc.get('name', '?')
            args = tc.get('arguments', {})
            if isinstance(args, str):
                try: args = json.loads(args)
                except Exception: pass
            buf = [f'  >> TOOL CALL: {name}']
            if isinstance(args, dict):
                for k, v in args.items():
                    vs = v if isinstance(v, str) else json.dumps(v, default=str)
                    vs, _ = redact(vs)
                    if len(vs) > cap:
                        vs = vs[:cap] + f'\n     [TRUNCATED: arg {k} was {len(vs)} chars]'
                    buf.append(f'     {k}: {vs}')
            else:
                buf.append(f'     {redact(str(args))[0]}')
            pieces.append('\n'.join(buf))
        body = '\n'.join(pieces)
        body_chars += len(body)
        if body.strip(): L.append(body)
        L.append('')
        L.append(SEPARATOR)
        L.append('')
    if stubbed:
        L.append(SEPARATOR)
        L.append(f'CLIPBOARD BUDGET REACHED — {stubbed} message(s) stubbed inline above '
                 '(user messages always included). Full export via EXPORT ALL (file).')
        L.append(SEPARATOR)
        L.append('')
    if file_sections or omissions:
        L.append('ATTACHED / REFERENCED FILES')
        L.append(SEPARATOR)
        L.append('')
        for p, txt, nr in file_sections:
            L.append(f'--- FILE: {p} ({os.path.getsize(p)} bytes, {nr} redactions) ---')
            L.append(txt)
            L.append(f'--- END FILE: {p} ---')
            L.append('')
        if omissions:
            L.append('OMITTED / UNAVAILABLE FILES')
            L.append(SEPARATOR)
            for o in omissions: L.append(f'- {o}')
            L.append('')
    L.append(SEPARATOR)
    L.append('END OF EXPORT')
    return '\n'.join(L), {'user': um, 'devin': dm, 'tool': tm,
                           'files': len(file_sections), 'omitted': len(omissions),
                           'redactions': redactions, 'stubbed': stubbed,
                           'body_chars': body_chars}

def export(session_id='latest', fmt='md', out=None, no_files=False,
           max_file_kb=256, stats=False, budget_mb=None):
    _load_live_secrets()
    c = _connect()
    sess = pick_session(c, session_id)
    msgs = load_messages(c, sess['id'])
    refs = [] if no_files else find_file_refs(msgs, max_file_kb)
    fsecs, omissions, _ = collect_files(refs, max_file_kb, budget=3_000_000)
    budget = int(budget_mb * 1_000_000) if budget_mb else None
    text, st = render(sess, msgs, fsecs, omissions, 0, fmt, budget)
    st['session_id'] = sess['id']; st['session_title'] = sess.get('title')
    st['chars'] = len(text); st['messages_total'] = len(msgs)
    if out:
        with open(out, 'w', encoding='utf-8') as f: f.write(text)
        st['out'] = out
    if stats: print(json.dumps(st))
    else: sys.stdout.write(text)
    return st

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', default='latest')
    ap.add_argument('--format', default='md', choices=['md', 'txt'])
    ap.add_argument('--out')
    ap.add_argument('--no-files', action='store_true')
    ap.add_argument('--max-file-kb', type=int, default=256)
    ap.add_argument('--stats', action='store_true')
    ap.add_argument('--budget-mb', type=float, default=None,
                    help='cap message-body chars; excess messages become marked stubs')
    a = ap.parse_args()
    export(a.session, a.format, a.out, a.no_files, a.max_file_kb, a.stats, a.budget_mb)
