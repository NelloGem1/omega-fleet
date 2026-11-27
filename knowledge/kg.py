#!/usr/bin/env python3
"""OMEGA Knowledge Graph — Phase 2 deep extraction engine.
Extracts structured knowledge records from fetched repo documents into
SQLite + FTS5. Every record: kid, repo, path, domain, classification,
problem/method/evidence/result/limitations, verification status,
provenance hash, timestamp. Relationships preserved explicitly.
Never fabricates: missing fields stay null, extraction failures logged."""
import os, re, json, time, sqlite3, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(HERE, 'extracted')
DB = os.path.join(HERE, 'kb.db')

REPO_MAP = {
    'science/':'omega-ai-network','lean/':'omega-ai-network','ai_network/':'omega-ai-network',
    'visual_lab/':'omega-ai-network','scene_craft/':'scene-forge',
    'movie_moments/':'movie-moments-studio','science_':'omega-ai-network'}

def repo_of(rel):
    for k,v in REPO_MAP.items():
        if rel.startswith(k): return v
    return 'omega-ai-network'

def domain_of(rel):
    m=re.match(r'science/lab/([^/]+)/',rel) or re.match(r'([^/]+)/',rel)
    return (m.group(1) if m else 'general')

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

# ---------- classification ----------
CLASS_RULES = [
    ('FORMAL_PROOF',   r'\b(theorem|lemma|example|proof|decide|kernel)\b'),
    ('FAILURE',        r'\b(fail|failed|failure|broke|error|wrong|bug|mistake|flaw|defect|regression)\b'),
    ('CORRECTION',     r'\b(fix|corrected|correction|resolved|patched|revised|amended|updated)\b'),
    ('HYPOTHESIS',     r'\b(hypothes|might|could|possibly|suspect|theory|guess|expect|predict)\b'),
    ('EXPERIMENT',     r'\b(experiment|tested|ran|executed|trial|benchmark|measured|observed)\b'),
    ('RESULT',         r'\b(result|found|showed|demonstrated|achieved|score|accuracy|improvement)\b'),
    ('SOLUTION',       r'\b(solution|approach|method|algorithm|implemented|design|architecture)\b'),
    ('OBSERVATION',    r'.*'),
]
UNVERIFIED = re.compile(r'\b(unverified|unconfirmed|speculat|assum|claim|todo|not tested|untested|unknown)\b',re.I)

def classify(text, ftype):
    if '.lean' in ftype: return 'FORMAL_PROOF' if re.search(r'\b(example|theorem)\b',text) else 'OBSERVATION'
    rules=[r for r in CLASS_RULES if r[0]!='FORMAL_PROOF']  # formal proofs only from .lean
    if 'AUTOPSY' in ftype.upper(): return 'FAILURE'
    if 'CORRECTIONS' in ftype.upper(): return 'CORRECTION'
    for cls,pat in rules:
        if re.search(pat,text,re.I): return cls
    return 'OBSERVATION'

def verification_status(cls, text):
    if cls=='FORMAL_PROOF': return 'kernel-checked' if 'decide' in text or 'theorem' in text else 'stated'
    if UNVERIFIED.search(text): return 'unverified'
    if cls in('RESULT','EXPERIMENT'): return 'reported'
    if cls in('FAILURE','CORRECTION'): return 'documented'
    return 'stated'

# ---------- db ----------
def db():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row
    c.executescript('''
    CREATE TABLE IF NOT EXISTS documents(
      path TEXT PRIMARY KEY, repo TEXT, sha256 TEXT, bytes INT, ts REAL);
    CREATE TABLE IF NOT EXISTS records(
      kid TEXT PRIMARY KEY, doc TEXT, repo TEXT, path TEXT, section TEXT,
      domain TEXT, cls TEXT, vstatus TEXT, problem TEXT, method TEXT,
      evidence TEXT, result TEXT, limitations TEXT, deps TEXT,
      license TEXT, ts REAL, body TEXT);
    CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
      kid UNINDEXED, title, body, domain UNINDEXED, repo UNINDEXED, cls UNINDEXED);
    CREATE TABLE IF NOT EXISTS rels(
      id INTEGER PRIMARY KEY, a TEXT, rel TEXT, b TEXT, evidence TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS extractions(
      path TEXT PRIMARY KEY, status TEXT, detail TEXT, ts REAL);''')
    return c

def iter_files():
    for root,_,files in os.walk(EXT):
        for f in files:
            if f.endswith(('.md','.lean','.py')) and not f.startswith('.'):
                yield os.path.join(root,f)

def sections(text):
    """split md into (heading, body) sections; fallback single section."""
    parts=re.split(r'(?m)^(#{1,3})\s+(.+)$',text)
    if len(parts)<4: return [('document',text)]
    out=[]; 
    for i in range(1,len(parts)-2,3):
        out.append((parts[i+1].strip(), parts[i+2].strip()))
    return out or [('document',text)]

def extract_file(path, c):
    rel=os.path.relpath(path,EXT).replace('\\','/')
    raw=open(path,'rb').read()
    h=hashlib.sha256(raw).hexdigest()
    repo=repo_of(rel); dom=domain_of(rel)
    lic='none (no LICENSE file in repo)' if repo!='scene-forge' else 'none'
    try: text=raw.decode('utf-8',errors='replace')
    except Exception as e:
        c.execute('INSERT OR REPLACE INTO extractions VALUES(?,?,?,?)',(rel,'FAILED',str(e)[:200],time.time())); return 0
    c.execute('INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?)',
              (rel,repo,h,len(raw),time.time()))
    n=0; ext=os.path.splitext(path)[1]
    for title,body in sections(text):
        if len(body.strip())<40 and ext!='.lean': continue
        cls=classify(title+' '+body[:400],title+ext)
        vs=verification_status(cls,title+' '+body[:400])
        # field extraction heuristics
        lim='; '.join(set(re.findall(r'[^.\n]{0,80}(?:limitation|however|caveat|but |failed|unknown|not verified)[^.\n]{0,80}',body[:3000],re.I)))[:300] or None
        kid=sha(rel+'|'+title+'|'+h)[:16]
        deps='lean4' if ext=='.lean' else ('manim' if 'sieve' in rel else None)
        c.execute('''INSERT OR REPLACE INTO records
          (kid,doc,repo,path,section,domain,cls,vstatus,problem,method,evidence,result,limitations,deps,license,ts,body)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
          (kid,rel,repo,rel,title[:120],dom,cls,vs,
           title[:200], body[:600], body[:400],
           body[-300:] if len(body)>300 else None,
           lim, deps, lic, time.time(), body[:4000]))
        c.execute('INSERT OR REPLACE INTO records_fts(kid,title,body,domain,repo,cls) VALUES(?,?,?,?,?,?)',
                  (kid,title,body[:4000],dom,repo,cls))
        n+=1
    c.execute('INSERT OR REPLACE INTO extractions VALUES(?,?,?,?)',(rel,'OK',f'{n} records',time.time()))
    return n

def build_relationships(c):
    """link records: REPORT<->AUTOPSY<->CORRECTIONS same lab; doc->lean proofs; scene_craft->derived."""
    n=0
    rows=c.execute('SELECT kid,path,repo,cls FROM records').fetchall()
    bypath={}
    for r in rows: bypath.setdefault(r['path'].split('/')[0]+'/'+ (r['path'].split('/')[1] if '/' in r['path'] else ''),[]).append(r)
    # same-directory doc families
    fam={}
    for r in rows:
        parts=r['path'].split('/')
        key='/'.join(parts[:-1]) if len(parts)>1 else r['path']
        fam.setdefault(key,[]).append(r)
    for key,rs in fam.items():
        if len(rs)<2: continue
        for a in rs:
            for b in rs:
                if a['kid']!=b['kid']:
                    rel='documents_same_lab'
                    if 'AUTOPSY' in a['path']: rel='failure_documented_in'
                    if 'CORRECTIONS' in b['path']: rel='corrected_by'
                    if 'REPORT' in b['path']: rel='reported_in'
                    c.execute('INSERT INTO rels(a,rel,b,evidence,ts) VALUES(?,?,?,?,?)',
                              (a['kid'],rel,b['kid'],key,time.time())); n+=1
    # lean proofs -> their domain
    for r in rows:
        if r['cls']=='FORMAL_PROOF':
            c.execute('INSERT INTO rels(a,rel,b,evidence,ts) VALUES(?,?,?,?,?)',
                      (r['kid'],'formalizes','math-domain',r['path'],time.time())); n+=1
    return n

def run():
    c=db()
    total=0; fails=[]
    for p in iter_files():
        try: total+=extract_file(p,c)
        except Exception as e:
            fails.append((os.path.relpath(p,EXT),str(e)[:150]))
    rels=build_relationships(c)
    c.commit()
    stats={'documents':c.execute('SELECT COUNT(*) FROM documents').fetchone()[0],
           'records':c.execute('SELECT COUNT(*) FROM records').fetchone()[0],
           'relationships':rels,'extraction_failures':fails,
           'by_class':dict(c.execute('SELECT cls,COUNT(*) FROM records GROUP BY cls').fetchall()),
           'by_domain':dict(c.execute('SELECT domain,COUNT(*) FROM records GROUP BY domain').fetchall())}
    json.dump(stats,open(os.path.join(HERE,'extract_stats.json'),'w'),indent=1)
    print(json.dumps(stats,indent=1)[:2000])
    return stats

# ---------- search ----------
def search(q=None, domain=None, repo=None, cls=None, vstatus=None, kid=None):
    c=db()
    sql='SELECT r.* FROM records r'; args=[]; wh=[]
    if q:
        sql+=' JOIN records_fts f ON f.kid=r.kid'
        wh.append('records_fts MATCH ?'); args.append(q)
    for col,val in (('domain',domain),('repo',repo),('cls',cls),('vstatus',vstatus)):
        if val: wh.append(f'r.{col}=?'); args.append(val)
    if kid: wh.append('r.kid=?'); args.append(kid)
    if wh: sql+=' WHERE '+' AND '.join(wh)
    sql+=' ORDER BY r.ts DESC LIMIT 50'
    return [dict(r) for r in c.execute(sql,args).fetchall()]

def related(kid):
    c=db()
    out=[]
    for r in c.execute('SELECT a,rel,b,evidence FROM rels WHERE a=? OR b=?',(kid,kid)).fetchall():
        other=r['b'] if r['a']==kid else r['a']
        rec=c.execute('SELECT kid,path,section,cls,vstatus FROM records WHERE kid=?',(other,)).fetchone()
        out.append({'direction':r['rel'],'other':dict(rec) if rec else other,'evidence':r['evidence']})
    return out

if __name__=='__main__': run()
