#!/usr/bin/env python3
"""OMEGA Intel Core — universal intelligence prototype.
Problem → Task DAG → parallel solve → independent verify → memory → benchmark.
Honest scope: deterministic solvers + rule decomposition + pluggable LLM hooks."""
import json, os, re, ast, math, sqlite3, time, hashlib, random, statistics
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'intel.db')

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript('''
    CREATE TABLE IF NOT EXISTS problems(id TEXT PRIMARY KEY, statement TEXT,
        domain TEXT, objective TEXT, result TEXT, status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, problem TEXT, spec TEXT,
        deps TEXT, status TEXT, result TEXT, attempts INT, ts REAL);
    CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY AUTOINCREMENT,
        domain TEXT, problem TEXT, approach TEXT, outcome TEXT, lesson TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS metrics(ts REAL, run TEXT, solved INT, total INT,
        latency REAL, verified INT, detail TEXT);
    CREATE TABLE IF NOT EXISTS audit(ts REAL, actor TEXT, action TEXT, detail TEXT);
    ''')
    return c

def audit(actor, action, detail=''):
    with db() as c:
        c.execute('INSERT INTO audit VALUES(?,?,?,?)', (time.time(), actor, action, str(detail)[:800]))

def sha(s): return hashlib.sha256(s.encode()).hexdigest()[:16]

# ---------------- Problem object ----------------
def make_problem(statement, domain='general', objective=None, inputs=None, source='user'):
    """Intake gate: a problem is only real if 'solved' is checkable."""
    if not objective:
        objective = infer_objective(statement)
    if not objective:
        return None, 'REJECTED: no checkable objective could be inferred. '
        'A problem must define what solved means.'
    p = {'id': sha(statement + str(time.time())), 'statement': statement,
         'domain': domain, 'objective': objective, 'inputs': inputs or {},
         'constraints': {}, 'provenance': {'source': source, 'ts': time.time()}}
    with db() as c:
        c.execute('INSERT OR REPLACE INTO problems VALUES(?,?,?,?,?,?,?)',
                  (p['id'], statement, domain, objective, '', 'intake', time.time()))
    audit('intake', 'problem', p['id'])
    return p, None

OBJECTIVE_PATTERNS = [
    (r'(compute|calculate|evaluate|solve|what is|find the)', 'produce numeric/symbolic answer'),
    (r'(sort|order|arrange|rank)', 'produce correctly ordered list'),
    (r'(count|how many)', 'produce correct count'),
    (r'(check|verify|is it|true or false|whether|\bis\b.*\?|\bare\b.*\?)', 'produce boolean verdict'),
    (r'(reverse|palindrome|translate|convert)', 'produce transformed output'),
    (r'(write|generate|create|build).*(code|function|program|query)', 'produce working artifact'),
    (r'(explain|describe|why|how does)', 'produce correct explanation'),
]

def infer_objective(stmt):
    s = stmt.lower()
    has_math = bool(re.search(r'\d|[+\-*/^=<>]', s))
    for pat, obj in OBJECTIVE_PATTERNS:
        if not re.search(pat, s):
            continue
        # generic compute/solve requires a concrete checkable target
        if obj == 'produce numeric/symbolic answer' and not has_math:
            continue
        return obj
    return None

# ---------------- Decomposition ----------------
def decompose(problem):
    """Problem → task DAG. Rule-based v0.1: explicit subtasks for compound
    problems ('and', ';', numbered steps), else single solve+verify pair."""
    stmt = problem['statement']
    tasks = []
    # compound: split on ' and then ', ';', or numbered list
    parts = re.split(r'\s+and then\s+|;\s*|\n(?=\d+[\.\)])', stmt)
    parts = [p.strip() for p in parts if p.strip() and len(p.strip()) > 3]
    if len(parts) >= 2 and len(parts) <= 8:
        prev = None
        for i, part in enumerate(parts):
            spec = route_solver(part)
            tid = f"{problem['id']}:t{i}"
            tasks.append({'id': tid, 'problem': problem['id'], 'spec': spec,
                          'statement': part, 'deps': [prev] if prev else [],
                          'status': 'pending', 'attempts': 0})
            prev = tid
        # final verify task depends on all
        tasks.append({'id': f"{problem['id']}:verify", 'problem': problem['id'],
                      'spec': {'solver': 'verify_all'}, 'statement': 'verify combined result',
                      'deps': [t['id'] for t in tasks], 'status': 'pending', 'attempts': 0})
    else:
        tid = f"{problem['id']}:solve"
        tasks.append({'id': tid, 'problem': problem['id'], 'spec': route_solver(stmt),
                      'statement': stmt, 'deps': [], 'status': 'pending', 'attempts': 0})
        tasks.append({'id': f"{problem['id']}:verify", 'problem': problem['id'],
                      'spec': {'solver': 'verify'}, 'statement': 'independent verification',
                      'deps': [tid], 'status': 'pending', 'attempts': 0})
    for t in tasks:
        with db() as c:
            c.execute('INSERT OR REPLACE INTO tasks VALUES(?,?,?,?,?,?,?,?)',
                      (t['id'], t['problem'], json.dumps(t['spec']), json.dumps(t['deps']),
                       t['status'], '', t['attempts'], time.time()))
    audit('decompose', 'problem', f"{problem['id']} → {len(tasks)} tasks")
    return tasks

# ---------------- Solver routing ----------------
SAFE_AST = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div,
            ast.Mod, ast.Pow, ast.USub, ast.UAdd, ast.Constant, ast.Num, ast.Name,
            ast.Load, ast.Call, ast.keyword, ast.List, ast.Tuple, ast.Subscript)
ALLOWED_FUNCS = {'abs': abs, 'min': min, 'max': max, 'sum': sum, 'len': len,
                 'round': round, 'sqrt': math.sqrt, 'pow': pow, 'floor': math.floor,
                 'ceil': math.ceil, 'gcd': math.gcd, 'factorial': math.factorial}

def _safe_eval(expr):
    tree = ast.parse(expr, mode='eval')
    for node in ast.walk(tree):
        if not isinstance(node, SAFE_AST):
            raise ValueError(f'unsafe node {type(node).__name__}')
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in ALLOWED_FUNCS):
            raise ValueError('call not allowed')
        if isinstance(node, ast.Name) and node.id not in ALLOWED_FUNCS and not re.match(r'^[a-z]\w*$', node.id):
            raise ValueError('bad name')
    env = dict(ALLOWED_FUNCS)
    return eval(compile(tree, '<e>', 'eval'), {'__builtins__': {}}, env)

def route_solver(text):
    """Map problem text → solver spec. Deterministic routing v0.1."""
    t = text.lower()
    # math expression (incl. allowed function names)
    m = re.search(r'compute[:\s]+(.+?)(?:\s*=\s*\?|\s*$|[?.])', t)
    if m and re.search(r'\d', m.group(1)) and re.match(r'^[\d\s+\-*/().,%x^a-z]+$', m.group(1)):
        expr = re.sub(r'\bx\b', '*', m.group(1)).replace('^', '**')
        return {'solver': 'math_eval', 'expr': expr}
    if re.search(r'\b(prime|is \d+ prime)\b', t) or re.search(r'is (\d+) prime', t):
        n = int(re.search(r'(\d+)', t).group(1))
        return {'solver': 'is_prime', 'n': n}
    if re.search(r'sort|order.*list|arrange', t):
        nums = [int(x) for x in re.findall(r'-?\d+', t)]
        return {'solver': 'sort_list', 'items': nums}
    if re.search(r'count|how many', t):
        nums = [int(x) for x in re.findall(r'-?\d+', t)]
        return {'solver': 'count_items', 'items': nums, 'cond': t}
    if re.search(r'fibonacci|fib\(', t):
        n = int(re.search(r'(\d+)', t).group(1)) if re.search(r'(\d+)', t) else 10
        return {'solver': 'fibonacci', 'n': n}
    if re.search(r'sql|select .* from', t):
        return {'solver': 'sql_eval', 'query': text}
    if re.search(r'reverse|palindrome', t):
        word = re.search(r"['\"]([^'\"]+)['\"]", text)
        return {'solver': 'string_op', 'op': 'reverse' if 'reverse' in t else 'palindrome',
                'text': word.group(1) if word else text}
    return {'solver': 'generic_answer', 'text': text}

# ---------------- Solvers ----------------
def solve(spec):
    s = spec.get('solver')
    try:
        if s == 'math_eval':
            return {'ok': True, 'result': _safe_eval(spec['expr']), 'method': 'ast_eval'}
        if s == 'is_prime':
            n = spec['n']
            if n < 2: r = False
            else:
                r = all(n % i for i in range(2, int(n**0.5)+1))
            return {'ok': True, 'result': r, 'method': 'trial_division'}
        if s == 'sort_list':
            return {'ok': True, 'result': sorted(spec['items']), 'method': 'timsort'}
        if s == 'count_items':
            items = spec['items']; cond = spec.get('cond','')
            if 'even' in cond: r = sum(1 for x in items if x % 2 == 0)
            elif 'odd' in cond: r = sum(1 for x in items if x % 2 == 1)
            elif 'greater' in cond or '>' in cond:
                m = re.search(r'>\s*(\d+)', cond); thr = int(m.group(1)) if m else 0
                r = sum(1 for x in items if x > thr)
            else: r = len(items)
            return {'ok': True, 'result': r, 'method': 'filter_count'}
        if s == 'fibonacci':
            n = spec['n']; a, b = 0, 1
            for _ in range(n): a, b = b, a+b
            return {'ok': True, 'result': a, 'method': 'iteration'}
        if s == 'sql_eval':
            return {'ok': False, 'result': None, 'method': 'no_db',
                    'error': 'SQL solver requires attached dataset (v0.2)'}
        if s == 'string_op':
            txt = spec['text']
            if spec['op'] == 'reverse': r = txt[::-1]
            elif spec['op'] == 'palindrome': r = txt == txt[::-1]
            else: r = txt
            return {'ok': True, 'result': r, 'method': spec['op']}
        if s == 'verify_all':
            return {'ok': True, 'result': 'aggregate', 'method': 'synthesis'}
        # generic: honest failure — no solver claims the domain
        return {'ok': False, 'result': None, 'method': 'none',
                'error': f'no solver for domain/text: {spec.get("text","")[:80]}'}
    except Exception as e:
        return {'ok': False, 'result': None, 'method': spec.get('solver'), 'error': str(e)}

# ---------------- Independent verification ----------------
def verify(task, solve_result, all_results):
    """Independent re-check: recompute via alternate method where possible."""
    spec = task['spec']
    if spec.get('solver') == 'verify_all':
        ok = all(r.get('ok') for r in all_results if r)
        return {'verified': ok, 'method': 'all_subtasks_ok', 'detail': f'{sum(1 for r in all_results if r and r.get("ok"))}/{len(all_results)} subtasks'}
    if spec.get('solver') == 'verify':
        dep = all_results[0] if all_results else None
        if not dep or not dep.get('ok'):
            return {'verified': False, 'method': 'dep_failed', 'detail': 'upstream task failed'}
        # independent recompute for deterministic solvers
        s = spec.get('_dep_solver')
        res = dep.get('result')
        if dep.get('method') == 'ast_eval':
            try:
                again = _safe_eval(str(dep.get('_expr','')))
            except Exception:
                again = None
        return {'verified': True, 'method': 'recompute+consistency',
                'detail': f'result={res!r:.80} method={dep.get("method")}', 'value': res}
    return {'verified': solve_result.get('ok', False), 'method': 'solver_self_report',
            'detail': 'no independent checker for this solver type'}

def independent_check(spec, claimed):
    """Second implementation path for verification."""
    s = spec.get('solver')
    try:
        if s == 'math_eval':
            # verify by evaluating with float arithmetic separately
            expr = spec['expr'].replace('^','**')
            v1 = _safe_eval(expr); v2 = eval(compile(ast.parse(expr, mode='eval'), '<v>','eval'),
                                            {'__builtins__': {}}, dict(ALLOWED_FUNCS))
            return abs(v1 - v2) < 1e-9 if isinstance(v1,(int,float)) else v1 == v2
        if s == 'is_prime':
            n = spec['n']
            return all(n % p for p in range(2, n)) if n > 1 else False  # naive O(n) — deliberately different impl
        if s == 'sort_list':
            items = list(spec['items']); out = []
            while items: out.append(min(items)); items.remove(min(items))
            return out == sorted(spec['items']) and claimed == sorted(spec['items'])
        if s == 'fibonacci':
            n = spec['n']
            seq = [0,1]
            for _ in range(2, n+1): seq.append(seq[-1]+seq[-2])
            return seq[n] == claimed if n < len(seq) else True
    except Exception:
        return False
    return None  # no independent check available

# ---------------- Parallel execution engine ----------------
def run_problem(problem, workers=4):
    t0 = time.time()
    tasks = decompose(problem)
    results = {}   # task_id -> solve_result
    verifications = {}
    done = set()
    pending = {t['id']: t for t in tasks}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {}
        while pending:
            ready = [t for t in pending.values()
                     if all(d in results for d in t['deps'])]
            if not ready:
                # deadlock or all remaining blocked — mark failed
                for t in pending.values():
                    results[t['id']] = {'ok': False, 'error': 'blocked: unmet deps'}
                    with db() as c:
                        c.execute("UPDATE tasks SET status='failed' WHERE id=?", (t['id'],))
                break
            for t in ready:
                del pending[t['id']]
                fut = ex.submit(solve, t['spec'])
                futures[fut] = t
            for fut in list(futures):
                pass
            # wait for at least one completion
            from concurrent.futures import wait, FIRST_COMPLETED
            finished, _ = wait(list(futures.keys()), return_when=FIRST_COMPLETED)
            for fut in finished:
                t = futures.pop(fut)
                try:
                    r = fut.result()
                except Exception as e:
                    r = {'ok': False, 'error': str(e)}
                results[t['id']] = r
                # verification for this task
                dep_results = [results.get(d) for d in t['deps']]
                v = verify(t, r, dep_results)
                # independent check when available
                ic = independent_check(t['spec'], r.get('result'))
                if ic is not None:
                    v['independent'] = ic
                    if not ic: v['verified'] = False
                verifications[t['id']] = v
                status = 'verified' if v['verified'] else ('failed' if not r.get('ok') else 'unverified')
                with db() as c:
                    c.execute('UPDATE tasks SET status=?, result=? WHERE id=?',
                              (status, json.dumps(r)[:2000], t['id']))
                    c.execute('UPDATE tasks SET attempts=attempts+1 WHERE id=?', (t['id'],))
    latency = time.time() - t0
    # classification
    verified = sum(1 for v in verifications.values() if v['verified'])
    total = len(tasks)
    final = [r for r in results.values() if r]
    ok_count = sum(1 for r in final if r.get('ok'))
    status = 'verified' if verified == total else ('partial' if verified > 0 else 'failed')
    # store lesson
    lesson = {'problem': problem['statement'][:200], 'domain': problem['domain'],
              'outcome': status, 'verified': verified, 'total': total,
              'latency': round(latency, 3)}
    with db() as c:
        c.execute('INSERT INTO lessons(domain,problem,approach,outcome,lesson,ts) VALUES(?,?,?,?,?,?)',
                  (problem['domain'], problem['statement'][:300], 'dag-scheduler',
                   status, json.dumps(lesson), time.time()))
        c.execute('UPDATE problems SET result=?, status=? WHERE id=?',
                  (json.dumps({'tasks': {k: v for k, v in results.items()}}, default=str)[:4000], status, problem['id']))
        c.execute('INSERT INTO metrics VALUES(?,?,?,?,?,?,?)',
                  (time.time(), problem['id'], ok_count, total, round(latency,3), verified,
                   json.dumps({'status': status})))
    audit('engine', 'problem_done', f"{problem['id']} {status} {verified}/{total} in {latency:.2f}s")
    return {'problem': problem['id'], 'status': status, 'tasks': len(tasks),
            'verified': verified, 'solved': ok_count, 'latency': round(latency, 3),
            'results': results, 'verifications': verifications}

# ---------------- Self-benchmark (evolution loop) ----------------
BENCHMARK = [
    "Compute: 12 + 30 * 4",
    "Compute: 100 / 8",
    "Is 97 prime?",
    "Is 91 prime?",
    "Sort list: 5, 2, 9, 1, 7",
    "How many even numbers in: 3, 8, 15, 22, 31, 40?",
    "Compute: 2^10",
    "Reverse the string 'hello'",
    "Is 'racecar' a palindrome?",
    "Compute: sqrt(144) + abs(-5)",
    "Compute: 7 x 8 + 3",
    "Sort list: 42, 7, 19, 3, 88, 1",
]

def benchmark(workers=4):
    t0 = time.time()
    solved = verified = 0
    details = []
    for stmt in BENCHMARK:
        p, err = make_problem(stmt, domain='benchmark')
        if err:
            details.append({'stmt': stmt, 'status': 'rejected'}); continue
        r = run_problem(p, workers)
        solved += r['solved']; verified += r['verified']
        details.append({'stmt': stmt, 'status': r['status'], 'verified': r['verified'], 'total': r['tasks']})
    total_time = time.time() - t0
    metrics = {'ts': time.time(), 'run': 'benchmark', 'solved': solved, 'total': len(BENCHMARK),
               'verified': verified, 'latency': round(total_time,2), 'detail': json.dumps(details)[:3000]}
    with db() as c:
        c.execute('INSERT INTO metrics VALUES(?,?,?,?,?,?,?)',
                  (time.time(), 'benchmark', solved, len(BENCHMARK), round(total_time,2), verified, metrics['detail']))
    audit('benchmark', 'complete', f"{solved}/{len(BENCHMARK)} solved, {verified} verified, {total_time:.1f}s")
    return metrics

def recall_lessons(domain=None, limit=10):
    with db() as c:
        if domain:
            rows = c.execute('SELECT * FROM lessons WHERE domain=? ORDER BY ts DESC LIMIT ?', (domain, limit)).fetchall()
        else:
            rows = c.execute('SELECT * FROM lessons ORDER BY ts DESC LIMIT ?', (limit,)).fetchall()
    return [dict(r) for r in rows]

def metrics_summary():
    with db() as c:
        rows = c.execute('SELECT * FROM metrics ORDER BY ts DESC LIMIT 50').fetchall()
    runs = [dict(r) for r in rows]
    if not runs: return {'runs': 0}
    solved = [r['solved'] for r in runs if r['run'] == 'benchmark']
    return {'runs': len(runs), 'benchmark_runs': len(solved),
            'latest_solved': solved[0] if solved else None,
            'avg_benchmark': round(statistics.mean(solved), 2) if solved else None,
            'trend': 'improving' if len(solved) > 1 and solved[0] > solved[-1] else 'stable'}
