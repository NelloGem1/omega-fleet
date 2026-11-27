#!/usr/bin/env python3
"""OMEGA MESH — shared communication contracts for the fleet.
Versioned event schema, ID generation, idempotency, marshal auth,
structured event log (events.jsonl), experiment tracking (experiments.jsonl).

Event schema v1:
  {"v":1, "id":"evt-...", "ts":epoch, "type":"task.start|task.done|task.fail|
   "svc.health|pipeline.step|audit", "service":"intel", "task_id":"task-...",
   "correlation_id":"corr-...", "idem_key":"...", "data":{...}}
"""
import json, os, time, secrets, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
FLEET = os.path.dirname(HERE)
EVENTS = os.path.join(FLEET, 'events.jsonl')
EXPERIMENTS = os.path.join(FLEET, 'experiments', 'experiments.jsonl')
SCHEMA_V = 1

def _key():
    kf = os.path.join(FLEET, 'marshal.key')
    return open(kf).read().strip() if os.path.exists(kf) else ''

def check_key(key):
    """Constant-time-ish marshal key check. Returns bool."""
    k = _key()
    return bool(k) and isinstance(key, str) and hashlib.sha256(key.encode()).digest() == hashlib.sha256(k.encode()).digest()

def new_id(prefix):
    return f"{prefix}-{secrets.token_hex(8)}"

def task_ids(idem_key=None):
    corr = new_id('corr')
    return new_id('task'), corr, idem_key

def emit(etype, service, data=None, task_id=None, corr=None, idem=None):
    """Append one versioned event. Never raises — logging must not break services."""
    try:
        ev = {'v': SCHEMA_V, 'id': new_id('evt'), 'ts': time.time(),
              'type': etype, 'service': service,
              'task_id': task_id, 'correlation_id': corr, 'idem_key': idem,
              'data': data or {}}
        with open(EVENTS, 'a', encoding='utf-8') as f:
            f.write(json.dumps(ev) + '\n')
        return ev['id']
    except Exception:
        return None

def record_experiment(task_id, service, action, params, result, latency_ms, verified=None):
    """Experiment tracking — every orchestrated run is a data point."""
    try:
        os.makedirs(os.path.dirname(EXPERIMENTS), exist_ok=True)
        exp = {'v': 1, 'exp_id': new_id('exp'), 'ts': time.time(), 'task_id': task_id,
               'service': service, 'action': action,
               'params_hash': hashlib.sha256(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:16],
               'result': result if isinstance(result, (int, float, str, bool, type(None))) else str(result)[:500],
               'latency_ms': latency_ms, 'verified': verified}
        with open(EXPERIMENTS, 'a', encoding='utf-8') as f:
            f.write(json.dumps(exp) + '\n')
        return exp['exp_id']
    except Exception:
        return None

def tail_events(n=100):
    try:
        lines = open(EVENTS, encoding='utf-8').read().strip().split('\n')
        return [json.loads(l) for l in lines[-n:] if l.strip()][::-1]
    except Exception:
        return []

def tail_experiments(n=100):
    try:
        lines = open(EXPERIMENTS, encoding='utf-8').read().strip().split('\n')
        return [json.loads(l) for l in lines[-n:] if l.strip()][::-1]
    except Exception:
        return []
