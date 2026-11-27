#!/usr/bin/env python3
"""BANK SIMULATION TESTS — 10 required cases against live :8911.
ALL funds SIMULATED-NON-REAL."""
import json, urllib.request, time
B='http://127.0.0.1:8911'
AT=open('admin_token.txt').read().strip()
DT=open('devin_token.txt').read().strip()
R=[]
def rec(n,ok,d=''):
    R.append({'test':n,'pass':bool(ok),'detail':str(d)[:300]})
    print(('PASS' if ok else 'FAIL'),n,'—',str(d)[:140])
def req(method,path,tok=None,body=None):
    r=urllib.request.Request(B+path,method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type':'application/json',**({'Authorization':'Bearer '+tok} if tok else {})})
    try:
        with urllib.request.urlopen(r,timeout=15) as f: return f.status,json.loads(f.read())
    except urllib.error.HTTPError as e:
        try: return e.code,json.loads(e.read())
        except Exception: return e.code,{}
def bal(a,tok=AT):
    s,r=req('GET',f'/api/accounts/{a}/balance',tok); return r.get('balance')

# --- setup: demo user gets token ---
s,r=req('POST','/api/token',AT,{'actor':'demo@omega','role':'user'})
UT=r['token']
# give demo user an account? register creates account w/o funds; use seeded acct_user_demo via admin token transfer? user role can't transfer from others — use admin to fund? demo acct exists w/ 5000.
DEMO='acct_user_demo'; DEVIN='acct_devin'; TREAS='acct_treasury'; GRO='acct_merchant_groceries'; TRV='acct_merchant_travel'

# T1 deposit simulation: admin grants via opening? use transfer equity->demo? equity has negative; instead admin creates deposit tx via transfer treasury->demo
b0=bal(DEMO)
s,r=req('POST','/api/transfer',AT,{'from':TREAS,'to':DEMO,'amount':10000,'idem_key':'t1dep'})
rec('T1_deposit',s==200 and bal(DEMO)==b0+10000,f"{b0}->{bal(DEMO)}")

# T2 withdrawal simulation: demo -> treasury
s,r=req('POST','/api/transfer',UT,{'from':DEMO,'to':TREAS,'amount':2500,'idem_key':'t2wd'})
rec('T2_withdrawal',s==200 and bal(DEMO)==b0+7500,f"bal={bal(DEMO)}")

# T3 purchase simulation: devin pays merchant (within per_tx cap 5000)
bD=bal(DEVIN); bG=bal(GRO)
s,r=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':4000,'kind':'purchase','idem_key':'t3pay'})
rec('T3_purchase',s==200 and bal(DEVIN)==bD-4000 and bal(GRO)==bG+4000,
    f"status={r.get('tx',{}).get('status')} devin={bal(DEVIN)} gro={bal(GRO)}")

# T4 failed payment: pay from suspended/empty acct
s,r=req('POST','/api/payment',UT,{'from':'acct_nonexistent','merchant':GRO,'amount':100,'idem_key':'t4fail'})
rec('T4_failed_payment',s==400 and 'error' in r,f"{s} {r.get('error')}")
# also insufficient funds
s,r=req('POST','/api/transfer',UT,{'from':DEMO,'to':TREAS,'amount':999999,'idem_key':'t4b'})
rec('T4b_insufficient',s==400,f"{s} {r.get('error')}")

# T5 duplicate payment: same idem_key twice
s1,r1=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':5000,'kind':'purchase','idem_key':'t5dup'})
s2,r2=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':5000,'kind':'purchase','idem_key':'t5dup'})
same = r1.get('tx',{}).get('id')==r2.get('tx',{}).get('id') and r1.get('tx',{}).get('id')
dev_after=bal(DEVIN)
rec('T5_duplicate',s1==200 and s2==200 and same and dev_after==bD-4000-5000,
    f"same_tx={same} devin={dev_after} (expect {bD-9000})")

# T6 insufficient funds covered in T4b; unauthorized payment: user tries devin-only? user paying is allowed—test suspended account
req('POST','/api/suspend',AT,{'account':DEMO,'suspended':True})
s,r=req('POST','/api/transfer',UT,{'from':DEMO,'to':TREAS,'amount':100,'idem_key':'t6unauth'})
req('POST','/api/suspend',AT,{'account':DEMO,'suspended':False})
rec('T6_suspended_blocked',s==400 and 'suspended' in str(r),f"{s} {r.get('error')}")

# T7 refund: refund t3 tx once; second refund must fail
txid=r1.get('tx',{}).get('id')  # t5dup tx actually; use t3 tx id from earlier
# re-fetch t3 tx id
s,lr=req('GET','/api/ledger',AT)
t3=[j for j in lr.get('journal',[]) if False]  # find via tx list? use payment resp instead
t3id=None
# simplest: create fresh purchase then refund it
s,r=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':3000,'kind':'purchase','idem_key':'t7pay'})
t3id=r['tx']['id']; bG2=bal(GRO); bD2=bal(DEVIN)
s1,r1=req('POST','/api/refund',DT,{'tx_id':t3id,'reason':'test'})
s2,r2=req('POST','/api/refund',DT,{'tx_id':t3id,'reason':'again'})
rec('T7_refund_once',s1==200 and s2==409 and bal(GRO)==bG2-3000 and bal(DEVIN)==bD2+3000,
    f"refund1={s1} refund2={s2} gro={bal(GRO)} devin={bal(DEVIN)}")

# T8 unauthorized: no token
s,r=req('POST','/api/transfer',None,{'from':DEMO,'to':TREAS,'amount':1})
rec('T8_no_auth',s==401,f"{s}")
# devin over per-tx cap (5000 centavos? per_tx=5000 => 5000 pesos? units are centavos-ish; amount 6000 >5000)
s,r=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':6000,'kind':'purchase','idem_key':'t8cap'})
rec('T8b_devin_cap',s==403,f"{s} {r.get('error')}")
# unapproved merchant
s,r=req('POST','/api/payment',DT,{'from':DEVIN,'to':TRV,'merchant':TRV,'amount':100,'kind':'transfer','idem_key':'t8c'})
rec('T8c_unapproved_payee',s==403,f"{s} {r.get('error')}")

# T9 account suspension covered T6; devin emergency suspend
req('POST','/api/devin/suspend',DT,{'suspended':True})
s,r=req('POST','/api/payment',DT,{'from':DEVIN,'to':GRO,'merchant':GRO,'amount':100,'kind':'purchase','idem_key':'t9sus'})
req('POST','/api/devin/suspend',AT,{'actor':'devin','suspended':False})
rec('T9_emergency_suspend',s==403,f"{s} {r.get('error')}")

# T10 ledger reconciliation
s,r=req('GET','/api/reconcile',AT)
rec('T10_reconcile',s==200 and r.get('ok'),f"{r.get('ok')} issues={r.get('issues')}")

# audit trail spot check
s,r=req('GET','/api/ledger',AT)
rec('audit_trail',len(r.get('audit',[]))>5,f"audit_rows={len(r.get('audit',[]))} journal_rows={len(r.get('journal',[]))}")

n=sum(x['pass'] for x in R)
json.dump({'ts':time.time(),'results':R,'pass':n,'total':len(R)},open('sim_results.json','w'),indent=1)
print(f"\n=== {n}/{len(R)} PASS ===")
