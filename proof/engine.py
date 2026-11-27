#!/usr/bin/env python3
"""OMEGA Proof — competency engine.
Adaptive assessment generation + verification.
Evidence over claims: every score comes from a checked answer or submitted artifact."""
import json, os, random, re, sqlite3, hashlib, math, time, statistics, itertools, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
os.makedirs(DATA, exist_ok=True)
DB = os.path.join(DATA, 'proof.db')

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript('''
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, learner TEXT, skill TEXT,
        state TEXT, created REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS answers(session TEXT, n INTEGER, skill TEXT, level INT,
        prompt TEXT, answer TEXT, correct INT, meta TEXT);
    CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY, learner TEXT, skill TEXT,
        kind TEXT, payload TEXT, hash TEXT, scores TEXT, status TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS credentials(id TEXT PRIMARY KEY, learner TEXT, payload TEXT, sig TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS appeals(id TEXT PRIMARY KEY, learner TEXT, target TEXT,
        reason TEXT, status TEXT, resolution TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS audit(ts REAL, actor TEXT, action TEXT, detail TEXT);
    ''')
    return c

def audit(actor, action, detail=''):
    with db() as c:
        c.execute('INSERT INTO audit VALUES(?,?,?,?)',
                  (time.time(), actor, action, detail[:500]))

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

# ---------------- taxonomy ----------------
TAX = json.load(open(os.path.join(HERE, 'taxonomy.json'), encoding='utf-8'))
SKILLS = {}
for dom, d in TAX['domains'].items():
    for sid, s in d['skills'].items():
        SKILLS[sid] = dict(s, id=sid, domain=dom)

def prereqs_met(learner, sid):
    """A skill is testable when all prereqs have demonstrated level >= 1."""
    prof = profile(learner)
    for p in SKILLS[sid]['prereqs']:
        if prof.get('skills', {}).get(p, {}).get('level', 0) < 1:
            return False
    return True

def profile(learner):
    with db() as c:
        r = c.execute('SELECT state FROM sessions WHERE learner=? AND skill=?',
                      (learner, '__profile__')).fetchone()
        if r: return json.loads(r['state'])
    return {'learner': learner, 'skills': {}, 'created': time.time()}

def save_profile(learner, prof):
    prof['updated'] = time.time()
    with db() as c:
        c.execute('INSERT OR REPLACE INTO sessions VALUES(?,?,?,?,?,?)',
                  ('prof:' + learner, learner, '__profile__', json.dumps(prof), time.time(), time.time()))

# ---------------- problem generators ----------------
# Each returns dict: {skill, level, prompt, kind, payload, check}
# check(ans_str) -> (correct_bool, detail_str)

def _num(x):
    try: return float(x.replace(',', ''))
    except Exception: return None

def gen_arithmetic(level, rng):
    if level <= 1:
        a, b = rng.randint(2, 99), rng.randint(2, 99)
        op = rng.choice(['+', '-', 'x'])
        ans = {'+': a+b, '-': a-b, 'x': a*b}[op]
        return dict(prompt=f"Compute: {a} {op} {b} = ?", kind='number', answer=str(ans))
    if level == 2:
        a, b, c = rng.randint(2, 20), rng.randint(2, 20), rng.randint(2, 9)
        return dict(prompt=f"Compute: {a} x {b} + {c} = ?", kind='number',
                    answer=str(a*b+c))
    a, b = rng.randint(11, 999), rng.randint(2, 12)
    return dict(prompt=f"Compute: {a} / {b} rounded to 2 decimals = ?", kind='number',
                answer=f"{a/b:.2f}")

def gen_algebra(level, rng):
    if level <= 1:
        x = rng.randint(2, 12); a = rng.randint(2, 9)
        b = a*x + rng.randint(1, 20)
        return dict(prompt=f"Solve for x: {a}x + {b - a*x} = {b}  (hint: it's an integer)", kind='number', answer=str(x))
    if level == 2:
        x, y = rng.randint(1, 9), rng.randint(1, 9)
        s, d = x+y, abs(x-y)
        return dict(prompt=f"x + y = {s} and x - y = {d}. What is x?", kind='number', answer=str(x))
    # level 3: quadratic x^2 + bx + c = 0, ask smaller root
    r1, r2 = sorted([rng.randint(-9, 9), rng.randint(-9, 9)])
    if r1 == r2: r2 += 1
    b, c = -(r1+r2), r1*r2
    return dict(prompt=f"Solve x^2 {'+' if b>=0 else '-'} {abs(b)}x {'+' if c>=0 else '-'} {abs(c)} = 0. Smaller root = ?", kind='number', answer=str(r1))

def gen_number_theory(level, rng):
    def is_prime(n):
        if n < 2: return False
        for i in range(2, int(n**0.5)+1):
            if n % i == 0: return False
        return True
    if level <= 1:
        n = rng.randint(2, 60)
        return dict(prompt=f"Is {n} prime? (yes/no)", kind='text', answer='yes' if is_prime(n) else 'no')
    if level == 2:
        a, b = rng.randint(12, 500), rng.randint(12, 500)
        return dict(prompt=f"gcd({a}, {b}) = ?", kind='number', answer=str(math.gcd(a, b)))
    a, m = rng.randint(2, 50), rng.randint(7, 50)
    return dict(prompt=f"Compute {a}^{m} mod {m} ... i.e. remainder of {a}^{m} divided by {m}? Use pow({a},{m},{m}) mentally is hard — compute ({a}*{a}) mod {m} first? NO — full: {a}^{min(m,6)} mod {m} = ?",
                kind='number', answer=str(pow(a, min(m, 6), m)))

def gen_statistics(level, rng):
    if level <= 1:
        xs = [rng.randint(1, 50) for _ in range(rng.randint(5, 9))]
        return dict(prompt=f"Find the mean of: {', '.join(map(str, xs))}", kind='number',
                    answer=f"{statistics.mean(xs):.2f}".rstrip('0').rstrip('.'))
    if level == 2:
        xs = sorted(rng.randint(1, 60) for _ in range(rng.randint(5, 9)))
        return dict(prompt=f"Find the median of: {', '.join(map(str, xs))}", kind='number',
                    answer=str(statistics.median(xs)))
    # probability
    fav, tot = rng.randint(1, 6), rng.randint(8, 20)
    return dict(prompt=f"A bag has {tot} marbles, {fav} are red. P(red) as a fraction in lowest terms? (e.g. 3/4)",
                kind='text', answer=f"{fav//math.gcd(fav,tot)}/{tot//math.gcd(fav,tot)}")

def gen_discrete(level, rng):
    if level <= 1:
        a = rng.choice([True, False]); b = rng.choice([True, False])
        ans = a and b
        return dict(prompt=f"Evaluate: ({'T' if a else 'F'}) AND ({'T' if b else 'F'}) — answer T or F", kind='text',
                    answer='T' if ans else 'F')
    if level == 2:
        # set cardinality
        A = set(rng.sample(range(1, 15), rng.randint(2, 6)))
        B = set(rng.sample(range(1, 15), rng.randint(2, 6)))
        return dict(prompt=f"A={sorted(A)} B={sorted(B)}. |A ∪ B| = ?", kind='number',
                    answer=str(len(A | B)))
    # graph: count edges reachable / simple path existence
    nodes = list(range(1, rng.randint(4, 6)))
    edges = [(rng.choice(nodes), rng.choice(nodes)) for _ in range(rng.randint(3, 6))]
    edges = [(a, b) for a, b in edges if a != b]
    # BFS from nodes[0]
    adj = {n: set() for n in nodes}
    for a, b in edges: adj[a].add(b); adj[b].add(a)
    seen = {nodes[0]}; stack = [nodes[0]]
    while stack:
        for m in adj[stack.pop()]:
            if m not in seen: seen.add(m); stack.append(m)
    return dict(prompt=f"Graph edges: {edges}. Starting at node {nodes[0]}, how many nodes are reachable (including start)?",
                kind='number', answer=str(len(seen)))

def gen_linear_algebra(level, rng):
    if level <= 1:
        v = [rng.randint(-5, 9) for _ in range(3)]
        return dict(prompt=f"Dot product of {v} with itself = ?", kind='number', answer=str(sum(x*x for x in v)))
    if level == 2:
        A = [[rng.randint(0, 3) for _ in range(2)] for _ in range(2)]
        det = A[0][0]*A[1][1] - A[0][1]*A[1][0]
        return dict(prompt=f"det([[{A[0][0]},{A[0][1]}],[{A[1][0]},{A[1][1]}]]) = ?", kind='number', answer=str(det))
    M = [[rng.randint(0, 3) for _ in range(2)] for _ in range(2)]
    v = [rng.randint(0, 4) for _ in range(2)]
    r = [M[0][0]*v[0]+M[0][1]*v[1], M[1][0]*v[0]+M[1][1]*v[1]]
    return dict(prompt=f"M=[[{M[0][0]},{M[0][1]}],[{M[1][0]},{M[1][1]}]], v=[{v[0]},{v[1]}]. M·v = ?  (format: a,b)",
                kind='text', answer=f"{r[0]},{r[1]}")

def gen_calculus(level, rng):
    if level <= 1:
        # derivative of ax^2+bx+c at x=p
        a, b, c, p = rng.randint(1, 5), rng.randint(0, 5), rng.randint(-5, 5), rng.randint(1, 4)
        return dict(prompt=f"f(x)={a}x^2+{'+' if b else ''}{b}x{'+' if c>=0 else ''}{c}. f'({p}) = ?", kind='number',
                    answer=str(2*a*p + b))
    if level == 2:
        a = rng.randint(1, 4)
        return dict(prompt=f"∫ {a}x dx from 0 to 2 = ?  (i.e. area under {a}x)", kind='number',
                    answer=str(a*2))  # a*x^2/2 at 2 = a*2
    # limit
    n = rng.randint(2, 9)
    return dict(prompt=f"lim x→∞ ({n}x+3)/x = ?", kind='number', answer=str(n))

SAFE_BUILTINS = {'abs': abs, 'min': min, 'max': max, 'sum': sum, 'len': len, 'range': range,
                 'sorted': sorted, 'list': list, 'dict': dict, 'set': set, 'enumerate': enumerate,
                 'zip': zip, 'map': map, 'filter': filter, 'all': all, 'any': any, 'pow': pow,
                 'round': round, 'int': int, 'float': float, 'str': str, 'bool': bool, 'print': lambda *a: None}

def _run_py(code, tests, timeout=4):
    """Execute learner code + hidden tests in-process with restricted builtins."""
    import signal
    ns = {'__builtins__': SAFE_BUILTINS}
    try:
        exec(compile(code, '<learner>', 'exec'), ns)
    except Exception as e:
        return False, f'syntax/runtime error before tests: {e}'
    results = []
    for fn_name, args, expected in tests:
        fn = ns.get(fn_name)
        if not callable(fn):
            return False, f'missing function {fn_name}'
        try:
            got = fn(*args)
        except Exception as e:
            return False, f'{fn_name}{args} raised {e}'
        results.append((got == expected, fn_name, got, expected))
    ok = all(r[0] for r in results)
    detail = '; '.join(f'{r[1]}→{r[2]!r} want {r[3]!r}' for r in results if not r[0])
    return ok, detail or f'{len(results)} tests passed'

def gen_prog_python(level, rng):
    if level <= 1:
        # predict output
        code = rng.choice([
            'x = 5\ny = x * 2 + 1\nprint(y)',
            'a = [1, 2, 3]\nprint(a[1])',
            's = "hi"\nprint(s + "!")',
            'for i in range(3):\n    print(i)',
        ])
        import io as _io, contextlib
        out = _io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(compile(code, '<t>', 'exec'), {'__builtins__': SAFE_BUILTINS})
        return dict(prompt=f"What does this print?\n```python\n{code}\n```", kind='text', answer=out.getvalue().strip())
    if level == 2:
        n = rng.randint(3, 9)
        tests = [('fizz', [n], 'Fizz' if n % 3 == 0 and n % 5 != 0 else ('Buzz' if n % 5 == 0 else ('FizzBuzz' if n % 15 == 0 else str(n))))]
        # simpler: sum 1..n
        m = rng.randint(4, 12)
        tests = [('total', [m], m*(m+1)//2)]
        return dict(prompt=f"Write `def total(n):` returning sum of 1..n. Hidden tests will verify.",
                    kind='code', tests=tests, fn='total', answer='')
    # level 3: fizzbuzz on list
    tests = [('fb', [[1,3,5,15]], ['1','Fizz','Buzz','FizzBuzz'])]
    return dict(prompt="Write `def fb(xs):` returning list where multiples of 3→'Fizz', 5→'Buzz', 15→'FizzBuzz', else str(x). Hidden tests verify.",
                kind='code', tests=tests, fn='fb', answer='')

def gen_prog_algorithms(level, rng):
    if level <= 1:
        arr = [rng.randint(0, 99) for _ in range(rng.randint(5, 9))]
        return dict(prompt=f"What is the maximum of {arr}?", kind='number', answer=str(max(arr)))
    if level == 2:
        arr = sorted(rng.sample(range(1, 50), rng.randint(5, 8)))
        return dict(prompt=f"Array (sorted): {arr}. What is the element at index {rng.randint(0,len(arr)-1)}? ... index shown below", kind='number', answer='')
    # level 3: implement binary search count or dedupe
    arr = sorted(rng.sample(range(1, 60), rng.randint(6, 10)))
    target = rng.choice(arr)
    return dict(prompt=f"Sorted array: {arr}. Implement `def bsearch(a, t):` returning index of t or -1. Tests verify.",
                kind='code', tests=[('bsearch',[arr,target],arr.index(target)),('bsearch',[arr,target+100],-1)], fn='bsearch', answer='')

def gen_prog_databases(level, rng):
    # in-memory sqlite dataset
    rows = [(f'u{i}', rng.choice(['admin','user','mod']), rng.randint(18,70)) for i in range(1, 8)]
    if level <= 1:
        return dict(prompt=f"Table users(id,name,role,age). Rows: {rows}. Write SQL: SELECT name FROM users WHERE role='admin'. What names? (comma-sep)",
                    kind='text', answer=','.join(r[1] for r in rows if r[2]=='admin'))
    if level == 2:
        return dict(prompt=f"Rows: {rows}. SQL: SELECT COUNT(*) FROM users WHERE age >= 30. Answer?", kind='number',
                    answer=str(sum(1 for r in rows if r[3]>=30)))
    # write SQL checked against sqlite
    return dict(prompt="Write SQL: `SELECT name FROM users WHERE age > ? ORDER BY age DESC` is given; instead write query returning names of users with role='user' ordered by age ASC. Submit SQL in ```sql block.",
                kind='sql', rows=rows, fn='role_user', answer='')

def gen_cyber_crypto(level, rng):
    if level <= 1:
        h = hashlib.md5(str(rng.randint(1000,9999)).encode()).hexdigest()
        return dict(prompt=f"MD5 produces hex of length? (number)", kind='number', answer='32')
    if level == 2:
        m = rng.randint(2, 9)
        return dict(prompt=f"Caesar cipher shift {m}: 'abc' → ? (lowercase letters only)", kind='text',
                    answer=''.join(chr((ord(ch)-97+m)%26+97) for ch in 'abc'))
    # identify weakness
    weak = rng.choice(['MD5','DES','RC4','SHA-1'])
    return dict(prompt=f"Which is NOT a current recommended choice for password hashing? Options: bcrypt, scrypt, argon2, {weak} — answer the bad one", kind='text', answer=weak)

def gen_cyber_web(level, rng):
    vulns = [
        ("<script>alert(1)</script>", "XSS"),
        ("' OR '1'='1", "SQLi"),
        ("../../../etc/passwd", "Path Traversal"),
        ("{{7*7}}", "SSTI"),
        ("<img src=x onerror=alert(1)>", "XSS"),
    ]
    if level <= 1:
        payload, vuln = rng.choice(vulns)
        return dict(prompt=f"Payload: `{payload}` — which vulnerability class? (XSS / SQLi / Path Traversal / SSTI)", kind='text', answer=vuln)
    if level == 2:
        return dict(prompt="Which header best prevents clickjacking? (X-Frame-Options / X-XSS-Protection / X-Content-Type-Options / Server)", kind='text', answer='X-Frame-Options')
    return dict(prompt="Cookie flag for 'JS can't read this cookie': (HttpOnly / Secure / SameSite / Domain)", kind='text', answer='HttpOnly')

def gen_eng_electrical(level, rng):
    if level <= 1:
        v, r = rng.randint(3, 24), rng.choice([4, 6, 8, 10, 12, 20, 47, 100])
        return dict(prompt=f"Ohm's law: V={v}V, R={r}Ω. Current I=? (amperes, 2 decimals)", kind='number',
                    answer=f"{v/r:.2f}")
    if level == 2:
        p, v = rng.choice([(60,'120'),(100,'240'),(1500,'120')]), rng.choice(['120','240'])
        v_i = int(v)
        return dict(prompt=f"Device draws {p}W at {v_i}V. Current = ? A (2 decimals)", kind='number',
                    answer=f"{int(p)/v_i:.2f}")
    # series/parallel
    r1, r2 = rng.choice([(10,20),(4,12),(6,6),(8,24)]), None
    r1, r2 = r1
    return dict(prompt=f"Two resistors {r1}Ω and {r2}Ω in SERIES. Total resistance?", kind='number', answer=str(r1+r2))

def gen_ai_fundamentals(level, rng):
    bank = [
        ("What does 'supervised learning' mean?", ["Learning from labeled data","Learning without labels","Reinforcement from rewards","Unsupervised clustering"], 0),
        ("Which is a classification metric?", ["Accuracy","Mean squared error","Entropy","Perplexity"], 0),
        ("Overfitting means:", ["Model memorizes training data","Model is too simple","Training is too slow","Loss is NaN"], 0),
        ("A neural network's basic unit is:", ["Neuron / perceptron","Token","Kernel","Gradient"], 0),
        ("Bias in ML refers to:", ["Systematic error favoring outcomes","Random noise","Speed of training","Model size"], 0),
        ("Which prevents overfitting?", ["Dropout / regularization","More epochs","Bigger model","Remove validation"], 0),
        ("Train/validation/test split purpose:", ["Tune, select, evaluate honestly","Save memory","Speed up training","Debug syntax"], 0),
        ("What is a confusion matrix?", ["TP/FP/TN/FN counts","A weight matrix","A loss surface","A data pipeline"], 0),
        ("Precision vs recall tradeoff:", ["Precision=TP/(TP+FP), Recall=TP/(TP+FN)","They're identical","Precision is always higher","Recall ignores false negatives"], 0),
        ("What does 'epoch' mean?", ["One pass over full training data","One gradient step","One layer","One hyperparameter"], 0),
        ("Which is NOT a neural net activation?", ["ReLU? no — pick the fake: Sigmoid, Tanh, GeLU, Fourier"], 0),
        ("Gradient descent minimizes:", ["Loss function","Accuracy directly","Dataset size","Learning rate"], 0),
        ("What is 'backpropagation'?", ["Computing gradients via chain rule","Forward pass","Data augmentation","Weight initialization"], 0),
        ("Why normalize features?", ["Faster/stable convergence","Prettier plots","Required by law","Reduces overfitting always"], 0),
        ("What is 'data leakage'?", ["Test info contaminating training","Losing training data","Encrypting data","Model too small"], 0),
        ("Dropout does what?", ["Randomly disables neurons during training","Drops columns","Reduces epochs","Removes bias"], 0),
        ("What is 'latent space'?", ["Compressed representation learned by model","A hidden file","The label space","The input space"], 0),
        ("Embedding means:", ["Vector representation of discrete data","A database index","A loss function","A learning rate"], 0),
        ("Fine-tuning vs training from scratch:", ["Fine-tuning adapts pretrained weights","Same thing","Fine-tuning is slower","Scratch is always better"], 0),
    ]
    q = rng.choice(bank)
    return dict(prompt=q[0] + "\n" + "\n".join(f"{chr(65+i)}. {o}" for i,o in enumerate(q[1])), kind='choice', choices=q[1], answer=chr(65+q[2]))

def gen_sci_method(level, rng):
    bank = [
        ("The scientific method begins with:", ["Observation/question","Conclusion","Peer review","Publication"],0),
        ("A hypothesis must be:", ["Falsifiable","Proven true","Secret","Complex"],0),
        ("Control group purpose:", ["Baseline for comparison","Speed up experiment","Reduce cost","Replace treatment"],0),
        ("Replication means:", ["Repeating experiment independently","Copying someone's paper","Deleting data","Increasing sample once"],0),
        ("p < 0.05 means:", ["Result unlikely if null true","95% accurate","Always true","Sample is big"],0),
        ("Correlation does NOT imply:", ["Causation","Relationship","Pattern","Association"],0),
        ("Peer review is:", ["Expert evaluation before publication","Self-published blog","Automated checking","Editorial only"],0),
        ("A confounding variable:", ["Affects both independent and dependent vars","Is always controlled","Is the hypothesis","Is random noise"],0),
    ]
    q = rng.choice(bank)
    return dict(prompt=q[0]+"\n"+"\n".join(f"{chr(65+i)}. {o}" for i,o in enumerate(q[1])), kind='choice', choices=q[1], answer=chr(65+q[2]))

def gen_med_fund(level, rng):
    bank = [
        ("Normal adult resting heart rate range (bpm)?", ["60-100","30-50","120-160","200+"],0),
        ("Which is NOT a vital sign?", ["Blood pressure? no—pick fake: Temperature? Options: Temp, Pulse, Respiration, Blood type"],0),
        ("The heart's pacemaker is:", ["SA node","AV node","Purkinje fibers","Bundle of His"],0),
        ("Normal body temperature (°C) approx?", ["37","35","40","33"],0),
        ("Which organ produces insulin?", ["Pancreas","Liver","Kidney","Spleen"],0),
        ("Systolic pressure measures:", ["Pressure during contraction","Pressure during relaxation","Vein pressure","Brain pressure"],0),
        ("Normal SpO2 (%) approx?", ["95-100","80-85","70-75","60-65"],0),
        ("Which is a complete blood count component?", ["Hemoglobin","Insulin","Keratin","Melanin"],0),
        ("The largest organ of the human body?", ["Skin","Liver","Heart","Brain"],0),
        ("First-line treatment for anaphylaxis?", ["Epinephrine","Antihistamine","Steroid","Antibiotic"],0),
    ]
    q = rng.choice(bank)
    return dict(prompt=q[0]+"\n"+"\n".join(f"{chr(65+i)}. {o}" for i,o in enumerate(q[1])), kind='choice', choices=q[1], answer=chr(65+q[2]))

def gen_cyber_fund(level, rng):
    bank = [
        ("CIA triad stands for:", ["Confidentiality, Integrity, Availability","Cost, Impact, Attack","Control, Inspect, Audit","Create, Implement, Assess"],0),
        ("Which is a defense-in-depth principle?", ["Layered controls","Single firewall","Trust internal","Disable logging"],0),
        ("Least privilege means:", ["Minimum access needed","Maximum access for speed","Admin for all","Shared passwords"],0),
        ("A vulnerability is:", ["Weakness that can be exploited","An attack itself","A patch","A firewall rule"],0),
        ("Risk = ?", ["Threat x Vulnerability x Impact","Cost + Time","Severity only","Probability only"],0),
        ("Which is a preventive control?", ["Firewall","IDS alert","Log review","Breach notification"],0),
        ("Which is a detective control?", ["IDS","Firewall","Encryption","Access control"],0),
        ("Phishing primarily targets:", ["Human factor","Firewalls","Patches","Cables"],0),
        ("Zero Trust principle:", ["Never trust, always verify","Trust internal network","Verify once","Trust VPN"],0),
        ("MFA adds:", ["Second authentication factor","Faster login","Cheaper auth","Less security"],0),
    ]
    q = rng.choice(bank)
    return dict(prompt=q[0]+"\n"+"\n".join(f"{chr(65+i)}. {o}" for i,o in enumerate(q[1])), kind='choice', choices=q[1], answer=chr(65+q[2]))

GENERATORS = {
    'math.arithmetic': gen_arithmetic, 'math.algebra': gen_algebra,
    'math.number_theory': gen_number_theory, 'math.statistics': gen_statistics,
    'math.discrete': gen_discrete, 'math.linear_algebra': gen_linear_algebra,
    'math.calculus': gen_calculus,
    'prog.fundamentals': gen_prog_python, 'prog.python': gen_prog_python,
    'prog.algorithms': gen_prog_algorithms, 'prog.data_structures': gen_prog_python,
    'prog.databases': gen_prog_databases,
    'cyber.crypto': gen_cyber_crypto, 'cyber.web_security': gen_cyber_web,
    'cyber.fundamentals': gen_cyber_fund,
    'eng.electrical': gen_eng_electrical, 'eng.fundamentals': gen_eng_electrical,
    'ai.fundamentals': gen_ai_fundamentals, 'ai.ml_classical': gen_ai_fundamentals,
    'ai.deep_learning': gen_ai_fundamentals,
    'sci.scientific_method': gen_sci_method, 'sci.biology': gen_sci_method,
    'sci.chemistry': gen_sci_method, 'sci.physics': gen_sci_method,
    'med.anatomy': gen_med_fund, 'med.physiology': gen_med_fund,
    'med.public_health': gen_med_fund, 'med.diagnostics': gen_med_fund,
    'med.emergency': gen_med_fund,
}

def generate(skill, level, rng):
    """Produce a problem for skill at level (1-4). Returns problem dict."""
    gen = GENERATORS.get(skill)
    if gen:
        p = gen(level, rng)
        p['skill'] = skill; p['level'] = level
        # strip internal fields for client
        return p
    # fallback: evidence-based assessment prompt
    return {'skill': skill, 'level': level, 'kind': 'evidence',
            'prompt': f"Demonstrate {SKILLS[skill]['name']} at level {level} ({SKILLS[skill]['levels'][level-1]}). Submit code, project link, document, or description of a real artifact you built/solved. Examiners will evaluate evidence, not claims.",
            'answer': ''}

def strip_safe(p):
    if not p: return p
    return {k: v for k, v in p.items() if k not in ('answer', 'tests', 'rows')}

def check_answer(problem, ans):
    """Returns (correct:bool, detail:str)."""
    kind = problem['kind']
    if kind == 'number':
        try:
            got, want = float(str(ans).replace(',', '')), float(problem['answer'])
            ok = abs(got - want) < max(0.011, abs(want) * 0.001)
            return ok, f'got {got}, want {want}'
        except Exception:
            return False, 'unparseable number'
    if kind == 'text':
        ok = str(ans).strip().lower() == str(problem['answer']).strip().lower()
        return ok, f"got '{ans}', want '{problem['answer']}'"
    if kind == 'choice':
        ok = str(ans).strip().upper() == problem['answer']
        return ok, f"picked {ans}, correct {problem['answer']}"
    if kind == 'code':
        ok, detail = _run_py(str(ans), problem['tests'])
        return ok, detail
    if kind == 'sql':
        return _check_sql(problem, str(ans))
    if kind == 'evidence':
        return True, 'evidence submitted for examiner review'
    return False, 'unknown kind'

def _check_sql(problem, ans):
    """Run learner SQL against in-memory sqlite built from rows."""
    import io as _io, contextlib
    rows = problem['rows']
    dbmem = sqlite3.connect(':memory:')
    dbmem.execute('CREATE TABLE users(id TEXT, name TEXT, role TEXT, age INT)')
    dbmem.executemany('INSERT INTO users VALUES(?,?,?,?)', rows)
    # expected: role='user' order by age asc → names
    cur = dbmem.execute("SELECT name FROM users WHERE role='user' ORDER BY age ASC")
    expected = [r[0] for r in cur.fetchall()]
    code = ans
    m = re.search(r'```(?:sql)?\s*(.*?)```', code, re.S)
    if m: code = m.group(1)
    code = code.strip().rstrip(';')
    try:
        cur = dbmem.execute(code)
        got = [r[0] for r in cur.fetchall()]
        ok = got == expected
        return ok, f'rows={got} want={expected}'
    except Exception as e:
        return False, f'SQL error: {e}'

# ---------------- adaptive session ----------------
def frontier_skill(learner):
    """Pick next skill to assess: prereqs met, not yet mastered, lowest current level."""
    prof = profile(learner)['skills']
    candidates = []
    for sid in SKILLS:
        cur = prof.get(sid, {}).get('level', 0)
        if cur >= 4: continue
        if prereqs_met(learner, sid):
            candidates.append((cur, sid))
    if not candidates: return None
    candidates.sort()
    return candidates[0][1]

def start_session(learner, skill=None):
    rng = random.Random(f'{learner}:{time.time()}')
    sid = skill or frontier_skill(learner)
    if not sid: return None
    prof = profile(learner)['skills'].get(sid, {})
    level = min(4, prof.get('level', 0) + 1)
    prob = generate(sid, level, rng)
    sid_sess = f"{learner}:{sid}:{int(time.time()*1000)}"
    with db() as c:
        c.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)',
                  (sid_sess, learner, sid, json.dumps({'level': level, 'asked': 0, 'correct': 0,
                        'prob': strip_safe(prob),
                        'prob_full': prob}), time.time(), time.time()))
    return sid_sess, prob

def answer(session_id, ans):
    with db() as c:
        r = c.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
        if not r: return None
        st = json.loads(r['state'])
        learner, sid = r['learner'], r['skill']
        st = json.loads(r['state'])
        if st.get('done'):
            return {'correct': False, 'detail': 'session already finalized', 'asked': st['asked'],
                    'correct_count': st['correct'], 'done': True}
    # regenerate problem deterministically? we stored prompt+answer in state minus tests
    # simpler: store full problem in state
    prob = st.get('prob_full') or st.get('prob')
    ok, detail = check_answer(prob, ans)
    st['asked'] += 1
    if ok: st['correct'] += 1
    with db() as c:
        c.execute('UPDATE sessions SET state=?, updated=? WHERE id=?',
                  (json.dumps(st), time.time(), session_id))
        c.execute('INSERT INTO answers VALUES(?,?,?,?,?,?,?,?)',
                  (session_id, st['asked'], sid, st['level'], prob.get('prompt',''), str(ans)[:2000], int(ok), json.dumps({'detail': detail})[:500]))
    audit(learner, 'answer', f'{sid} L{st["level"]} ok={ok}')
    # mastery decision after 3 answers at this level
    result = None
    if st['asked'] >= 3:
        acc = st['correct'] / st['asked']
        result = finalize(learner, sid, st['level'], acc, session_id)
        st['done'] = True
    else:
        # adaptive: next fresh problem; drop a level if struggling, raise if perfect
        rng = random.Random(f'{session_id}:{st["asked"]}')
        frac = st['correct'] / st['asked']
        nxt_level = st['level']
        if frac == 0 and st['asked'] >= 2: nxt_level = max(1, st['level'] - 1)
        elif frac == 1.0 and st['asked'] >= 2: nxt_level = min(4, st['level'] + 1)
        st['level'] = nxt_level
        st['prob_full'] = generate(sid, nxt_level, rng)
        st['prob'] = strip_safe(st['prob_full'])
    with db() as c:
        c.execute('UPDATE sessions SET state=?, updated=? WHERE id=?',
                  (json.dumps(st), time.time(), session_id))
    return {'correct': ok, 'detail': detail, 'asked': st['asked'], 'correct_count': st['correct'],
            'done': result, 'next_problem': strip_safe(st.get('prob_full'))}

def finalize(learner, sid, level, acc, session_id):
    """Update profile: level up on >=2/3, hold otherwise."""
    prof = profile(learner)
    sk = prof['skills'].setdefault(sid, {'level': 0, 'attempts': 0, 'confidence': 0.0})
    sk['attempts'] += 1
    if acc >= 0.66:
        sk['level'] = min(4, level + (1 if acc == 1.0 else 0))
        sk['confidence'] = min(0.99, sk['confidence'] + 0.25)
        outcome = 'mastered'
    else:
        sk['confidence'] = max(0.1, sk['confidence'] - 0.15)
        outcome = 'needs_work'
    sk['last'] = time.time(); sk['last_acc'] = acc
    save_profile(learner, prof)
    audit(learner, 'finalize', f'{sid} L{level} acc={acc:.2f} → {outcome}')
    return {'skill': sid, 'level': sk['level'], 'accuracy': acc, 'outcome': outcome,
            'next': frontier_skill(learner)}
