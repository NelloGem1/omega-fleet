#!/usr/bin/env python3
"""AGENT B — EXTERNAL research intelligence (ChatGPT or any external agent).

Two honest integration paths:

1. EXCHANGE WORKFLOW (always available): an external agent submits a research
   document via POST /api/research/<id>/external_doc (paste, file, or API).
   The document is schema-validated, versioned, archived. This is the
   documented path for actual ChatGPT — OMEGA cannot call ChatGPT directly.

2. LLM PROXY (optional): generate an external-agent draft via the pollinations
   text API. HONEST LABEL: the model is whatever pollinations serves — it is
   NOT ChatGPT and is not claimed to be. Output is marked
   agent_backend='external_llm:pollinations' and every claim defaults to
   UNVERIFIED until cross-examined.
"""
import os, sys, json, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core as C

POLLINATIONS = 'https://text.pollinations.ai/'

def _chat(prompt, timeout=90):
    payload = {'model': 'openai',
               'messages': [{'role': 'user', 'content': prompt}]}
    req = urllib.request.Request(POLLINATIONS, data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json', 'User-Agent': 'OMEGA-collab/1'})
    r = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    try: return r['choices'][0]['message']['content']
    except Exception: return json.dumps(r)[:4000]

EXTERNAL_PROMPT = """You are an independent research agent examining a question.
Do NOT assume any prior conclusions. Provide ONLY what you can support.

QUESTION: {q}
OBJECTIVE: {o}

Respond with a JSON object with EXACTLY these keys:
question, objective, methodology, observations (list), evidence (list),
sources (list of {type,ref} — only sources you actually know), hypotheses (list),
facts (list), uncertainties (list), contradictions (list), limitations (list),
preliminary_conclusion (string),
claims (list of {{cid:"EC001",text,evidence_class,sources}}).

evidence_class MUST be one of: VERIFIED FACT, SUPPORTED FINDING, OBSERVATION,
HYPOTHESIS, SPECULATION, DISPUTED CLAIM, UNKNOWN, UNVERIFIED.
Rules: VERIFIED FACT only for things you can cite a primary source for;
HYPOTHESIS for unproven explanations; UNKNOWN when you don't know.
Never fabricate citations. If unsure of a source, say UNKNOWN.
Output ONLY the JSON object, no prose."""

def _extract_json(text):
    text = text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```[a-z]*\n?|\n?```$', '', text, flags=re.S).strip()
    try: return json.loads(text)
    except Exception:
        m = re.search(r'\{.*\}', text, re.S)
        if m:
            try: return json.loads(m.group(0))
            except Exception: pass
    return None

import re

def llm_findings(question, objective='', timeout=90):
    """Generate an external-agent findings doc via pollinations text API.
    Returns (doc, meta). Raises on API failure — never fabricates."""
    prompt = EXTERNAL_PROMPT.replace('{q}', question).replace('{o}', objective or 'independent research')
    raw = _chat(prompt, timeout=timeout)
    doc = _extract_json(raw)
    if doc is None:
        return None, {'error': 'LLM output was not valid JSON', 'raw_head': raw[:300]}
    # enforce honest labeling + conservative defaults
    doc['agent'] = 'external'
    doc['agent_backend'] = 'external_llm:pollinations (NOT ChatGPT — model identity per provider)'
    doc['generated_by'] = 'agent_ext.py llm proxy'
    doc['ts'] = time.time()
    for cl in doc.get('claims') or []:
        cl.setdefault('cid', f'EC{len(doc["claims"]):03d}')
        cl.setdefault('evidence_class', 'UNVERIFIED')
        cl.setdefault('sources', [])
        cl.setdefault('provenance', 'external_llm_output')
    ok, errs = C.validate_doc(doc)
    return (doc if ok else None), {'schema_ok': ok, 'schema_errors': errs,
                                   'raw_chars': len(raw),
                                   'backend': doc.get('agent_backend')}

def import_doc(rid, doc, actor='external', agent='external', kind='findings'):
    """Exchange-workflow entry: validate + version + archive an external doc."""
    if agent != 'external': return {'error': "agent must be 'external'"}
    r = C.store_doc(rid, agent, kind, doc, actor=actor)
    if 'error' in r: return r
    # mark awaiting cross-examination
    docs = C.get_docs(rid, kind='findings')
    agents = {d['agent'] for d in docs}
    if 'omega' in agents and 'external' in agents:
        C.set_status(rid, 'under_cross_examination', actor)
    return r
