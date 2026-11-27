#!/usr/bin/env python3
"""AGENT A — OMEGA Research Intelligence.

Investigates using LOCAL evidence only: the knowledge graph (kb.db), fleet
documents, and explicitly declared local experiments. Distinguishes local
observations from external claims — never launders external info as its own.
No web access inside the agent; external corroboration arrives via Agent B.
"""
import os, sys, json, time, re
HERE = os.path.dirname(os.path.abspath(__file__))
FLEET = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FLEET, 'knowledge'))
import core as C

def _kb_search(question, k=8):
    """Query the OMEGA knowledge graph. Returns record dicts or []."""
    try:
        import kg
        # FTS5 query: OR of significant terms
        terms = [t for t in re.findall(r'[a-zA-Z]{3,}', question)][:6]
        if not terms: return []
        q = ' OR '.join(terms)
        return kg.search(q=q)[:k]
    except Exception:
        return []

def _fleet_docs(question, k=5):
    """Search fleet markdown reports for relevant passages."""
    hits = []
    terms = set(t.lower() for t in re.findall(r'[a-zA-Z]{4,}', question))
    for root, _, files in os.walk(FLEET):
        if any(x in root for x in ('__pycache__', 'archive', 'node_modules', '.git')):
            continue
        for f in files:
            if not f.endswith(('.md', '.txt')): continue
            p = os.path.join(root, f)
            try:
                if os.path.getsize(p) > 400_000: continue
                txt = open(p, encoding='utf-8', errors='replace').read()
            except Exception: continue
            low = txt.lower()
            score = sum(1 for t in terms if t in low)
            if score >= 2:
                # grab best-matching paragraph
                paras = [x.strip() for x in re.split(r'\n\s*\n', txt) if x.strip()]
                best = max(paras, key=lambda x: sum(1 for t in terms if t.lower() in x.lower()), default='')
                hits.append({'path': os.path.relpath(p, FLEET), 'score': score,
                             'excerpt': best[:600]})
    hits.sort(key=lambda h: -h['score'])
    return hits[:k]

def investigate(question, objective=''):
    """Produce an OMEGA findings document. All claims carry provenance.
    Returns (doc, stats)."""
    kb_hits = _kb_search(question)
    doc_hits = _fleet_docs(question)
    claims, evidence, sources, facts = [], [], [], []
    cid = 0
    for h in kb_hits:
        cid += 1
        body = (h.get('body') or h.get('result') or h.get('problem') or '')[:400]
        claims.append({'cid': f'OC{cid:03d}', 'text': body or f'KB record {h["kid"]}',
            'evidence_class': 'OBSERVATION',
            'provenance': f'local_kb:{h["kid"]}',
            'sources': [f'knowledge/kb.db#{h["kid"]}'],
            'note': f'cls={h.get("cls")} vstatus={h.get("vstatus")} repo={h.get("repo")}'})
        evidence.append({'kind': 'local_kb_record', 'ref': h['kid'],
                         'classification': h.get('cls'), 'vstatus': h.get('vstatus')})
        sources.append({'type': 'local', 'ref': f'kb.db#{h["kid"]}', 'path': h.get('path')})
    for h in doc_hits:
        cid += 1
        claims.append({'cid': f'OC{cid:03d}', 'text': h['excerpt'],
            'evidence_class': 'OBSERVATION',
            'provenance': f'local_file:{h["path"]}',
            'sources': [h['path']]})
        evidence.append({'kind': 'local_file_excerpt', 'ref': h['path'], 'score': h['score']})
        sources.append({'type': 'local', 'ref': h['path']})
    n = len(claims)
    doc = {
        'question': question,
        'objective': objective or 'independent local investigation',
        'agent': 'omega',
        'methodology': ('Searched OMEGA knowledge graph (FTS5) and fleet document '
                        'corpus for records matching question terms. Local '
                        'observations only — no external sources consulted by '
                        'this agent. Evidence classes assigned conservatively.'),
        'observations': [c['text'][:200] for c in claims[:10]],
        'evidence': evidence,
        'sources': sources,
        'hypotheses': [],
        'facts': facts,
        'uncertainties': [
            'Local archive coverage is incomplete — absence of evidence is not evidence of absence.',
            'Fleet documents are self-reported; their claims are OBSERVATION class unless independently verified.',
        ] + ([f'Only {n} local records found — thin evidence base.'] if n < 3 else []),
        'contradictions': [],
        'limitations': [
            'No web access — cannot corroborate against external sources.',
            'KB records inherit their original verification status; most are OBSERVATION/UNVERIFIED.',
            'Keyword matching may miss relevant records phrased differently.',
        ],
        'preliminary_conclusion': (
            f'Local evidence base contains {n} potentially relevant records. '
            'No claim promoted beyond OBSERVATION without independent verification. '
            'Awaiting external-agent findings for cross-examination.' if n else
            'No relevant local records found. Research question may be outside '
            'OMEGA archive coverage — flagged as evidence gap.'),
        'claims': claims,
        'generated_by': 'agent_omega.py', 'ts': time.time(),
    }
    ok, errs = C.validate_doc(doc)
    stats = {'kb_hits': len(kb_hits), 'doc_hits': len(doc_hits), 'claims': n,
             'schema_ok': ok, 'schema_errors': errs}
    return doc, stats

def submit_findings(rid, question, objective='', actor='omega'):
    doc, stats = investigate(question, objective)
    r = C.store_doc(rid, 'omega', 'findings', doc, actor=actor)
    if 'error' in r: return r
    C.set_status(rid, 'awaiting_exchange', actor)
    return {'doc': r, 'stats': stats}
