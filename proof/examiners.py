#!/usr/bin/env python3
"""OMEGA Proof — independent examiner panel.
Four specialized examiners evaluate evidence submissions.
Each returns rubric scores + confidence + red flags.
Consistency engine detects anomalies across a learner's history."""
import json, re, time, hashlib, statistics, math
import engine

def _words(t): return set(re.findall(r'[a-z]{4,}', t.lower()))

# ---------- THEORIST: conceptual correctness ----------
def theorist(evidence):
    """Scores how well the artifact demonstrates understanding.
    Heuristics: length/depth, structure, domain vocabulary, reasoning markers."""
    text = (evidence.get('title','') + ' ' + evidence.get('body','') + ' ' + evidence.get('url','')).lower()
    domain = engine.SKILLS.get(evidence['skill'], {}).get('domain','')
    vocab = {
        'programming': ['function','algorithm','complexity','test','debug','refactor','api','data structure','edge case'],
        'mathematics': ['proof','derivation','theorem','equation','convergence','induction','lemma'],
        'cybersecurity': ['vulnerability','exploit','mitigation','attack surface','threat model','payload','sanitization'],
        'science': ['hypothesis','experiment','control','variable','replication','measurement','uncertainty'],
        'medicine': ['pathophysiology','differential','prognosis','contraindication','evidence-based'],
        'engineering': ['tolerance','load','stress','efficiency','materials','specification'],
        'ai_ml': ['training','validation','loss','gradient','overfitting','feature','inference'],
        'research': ['methodology','citation','sample','significance','reproducibility','peer'],
        'creative': ['composition','narrative','visual hierarchy','technique','style','iteration'],
        'practical': ['procedure','safety','measurement','material','finish','maintenance'],
    }.get(domain, ['demonstrate','because','therefore','analysis','result','method'])
    hits = sum(1 for w in vocab if w in text)
    depth = min(1.0, len(text) / 3000)
    structure = min(1.0, len(re.findall(r'(^|\n)\s*(#+|\d+\.|step|first|second|finally|conclusion)', text)) / 4)
    reasoning = min(1.0, len(re.findall(r'\b(because|therefore|however|thus|since|whereas|trade-?off|limitation)\b', text)) / 5)
    score = round(0.35*min(1,hits/5) + 0.25*depth + 0.2*structure + 0.2*reasoning, 3)
    flags = []
    if len(text) < 200: flags.append('THIN_CONTENT')
    if hits == 0: flags.append('NO_DOMAIN_VOCABULARY')
    return {'examiner': 'theorist', 'score': score, 'confidence': 0.7,
            'notes': f'vocab_hits={hits} depth={depth:.2f} structure={structure:.2f} reasoning={reasoning:.2f}',
            'flags': flags}

# ---------- PRACTITIONER: execution quality ----------
def practitioner(evidence):
    """Scores practical execution: code runs, links live-ish, artifacts concrete."""
    kind = evidence.get('kind','')
    body = evidence.get('body','')
    url = evidence.get('url','')
    score = 0.3; notes = []; flags = []
    if kind == 'code' or '```' in body:
        code = body
        m = re.search(r'```(?:\w+)?\s*(.*?)```', body, re.S)
        if m: code = m.group(1)
        # crude quality signals
        has_func = bool(re.search(r'def |function |fn |class ', code))
        has_test = 'test' in body.lower() or 'assert' in code
        has_error_handling = bool(re.search(r'try|except|catch|if .*(None|error)', code))
        lines = len([l for l in code.splitlines() if l.strip()])
        score += 0.2*has_func + 0.2*has_test + 0.15*has_error_handling + 0.15*min(1, lines/30)
        notes.append(f'code_lines={lines} func={has_func} test={has_test} err={has_error_handling}')
        if not has_func and lines > 3: flags.append('NO_FUNCTIONS')
    if kind == 'link' or url:
        score += 0.15
        notes.append('external_artifact_linked')
        if not re.match(r'https?://', url or ''): flags.append('BAD_URL')
    if kind == 'document' or len(body) > 400:
        score += 0.15
        notes.append('substantive_document')
    if kind == 'video' or kind == 'image':
        score += 0.1
        flags.append('MEDIA_NEEDS_HUMAN_REVIEW')
    score = round(min(1.0, score), 3)
    return {'examiner': 'practitioner', 'score': score, 'confidence': 0.65,
            'notes': '; '.join(notes) or 'generic artifact', 'flags': flags}

# ---------- SKEPTIC: consistency & manipulation detection ----------
def skeptic(evidence, history=None):
    """Flags inconsistencies, recycled content, implausible claims."""
    body = (evidence.get('body','') + ' ' + evidence.get('title','')).lower()
    flags = []
    score = 0.9  # skeptic starts trusting, deducts
    # recycled content: exact-hash dupes handled at store level; here check buzzword stuffing
    buzz = len(re.findall(r'\b(revolutionary|cutting-edge|game-changing|synergy|leverage|paradigm|disruptive|world-class|best-in-class)\b', body))
    if buzz >= 3: flags.append('BUZZWORD_STUFFING'); score -= 0.15
    # vague claims without specifics
    specifics = len(re.findall(r'\d|%|version|commit|test|benchmark|result', body))
    if len(body) > 300 and specifics < 3:
        flags.append('VAGUE_CLAIMS'); score -= 0.15
    # impossible speed claims
    if re.search(r'(overnight|in minutes|instantly|no-code).{0,30}(full|complete|production)', body):
        flags.append('IMPLAUSIBLE_CLAIM'); score -= 0.1
    # history-based: same body hash reused
    if history:
        h = evidence.get('hash','')
        if h and sum(1 for e in history if e.get('hash')==h and e.get('id')!=evidence.get('id')) > 0:
            flags.append('DUPLICATE_ARTIFACT'); score -= 0.3
    return {'examiner': 'skeptic', 'score': round(max(0.0, score), 3), 'confidence': 0.75,
            'notes': f'buzz={buzz} specifics={specifics}', 'flags': flags}

# ---------- REPRODUCER: reproducibility ----------
def reproducer(evidence):
    """Scores whether results can be reproduced: steps, versions, environment."""
    body = evidence.get('body','').lower()
    score = 0.2; notes = []; flags = []
    checks = {
        'steps_listed': bool(re.search(r'(step \d|1\.|first,|then|finally|procedure)', body)),
        'versions_pinned': bool(re.search(r'(version|v?\d+\.\d+|commit|sha|python \d|node \d)', body)),
        'environment': bool(re.search(r'(os|windows|linux|macos|docker|env|requirement|dependency)', body)),
        'expected_output': bool(re.search(r'(output|result|expect|return|=>|->)', body)),
        'command_line': bool(re.search(r'```\s*\$|\$ |npm |pip |python |git |docker ', body)),
    }
    for k, v in checks.items():
        if v: score += 0.16; notes.append(k)
    score = round(min(1.0, score), 3)
    if not checks['steps_listed']: flags.append('NO_STEPS')
    if not checks['versions_pinned']: flags.append('NO_VERSIONS')
    return {'examiner': 'reproducer', 'score': score, 'confidence': 0.7,
            'notes': ' '.join(notes), 'flags': flags}

EXAMINERS = [theorist, practitioner, skeptic, reproducer]

def examine(evidence, history=None):
    """Run full panel. Returns consensus score, per-examiner detail, flags, needs_human."""
    results = [fn(evidence) if fn is not skeptic else fn(evidence, history) for fn in EXAMINERS]
    scores = [r['score'] for r in results]
    consensus = round(statistics.mean(scores), 3)
    spread = max(scores) - min(scores)
    flags = sorted(set(f for r in results for f in r['flags']))
    # inconsistency detection
    if spread > 0.5:
        flags.append('EXAMINER_DISAGREEMENT')
    hard_flags = {'DUPLICATE_ARTIFACT', 'IMPLAUSIBLE_CLAIM', 'MEDIA_NEEDS_HUMAN_REVIEW', 'EXAMINER_DISAGREEMENT', 'THIN_CONTENT'}
    needs_human = bool(set(flags) & hard_flags) or consensus < 0.35 or consensus > 0.9 and len(evidence.get('body','')) < 100
    return {'scores': scores, 'consensus': consensus, 'spread': round(spread,3),
            'examiners': results, 'flags': flags, 'needs_human': needs_human,
            'methodology': 'panel-v1: heuristics + consistency engine; LLM examiners pluggable'}

# ---------- learner-level consistency ----------
def consistency_check(learner):
    """Scan learner's full answer+evidence history for manipulation signals."""
    with engine.db() as c:
        answers = [dict(r) for r in c.execute(
            "SELECT * FROM answers a JOIN sessions s ON a.session=s.id WHERE s.learner=?", (learner,))]
        ev = [dict(r) for r in c.execute('SELECT * FROM evidence WHERE learner=?', (learner,))]
    flags = []
    if len(answers) >= 6:
        accs = [r['correct'] for r in answers]
        # superhuman consistency: >98% over many attempts
        if sum(accs)/len(accs) > 0.98 and len(accs) > 20:
            flags.append('SUSPICIOUS_CONSISTENCY')
        # inhuman speed: answers <1.5s apart can't be detected from db (no timing) — skip
        # same answer text repeated
        from collections import Counter
        cnt = Counter(r['answer'] for r in answers)
        if cnt.most_common(1)[0][1] > len(answers)*0.5:
            flags.append('REPEATED_ANSWERS')
    if len(ev) >= 3:
        hashes = [e['hash'] for e in ev]
        if len(set(hashes)) < len(hashes)*0.7:
            flags.append('ARTIFACT_REUSE')
    return {'learner': learner, 'flags': flags, 'answers': len(answers), 'evidence': len(ev),
            'checked': time.time()}
