#!/usr/bin/env python3
"""Proof Engine credentials — HMAC-SHA256 signed capability tokens.

Token format: base64url(payload_json).base64url(hmac_sha256)
Key lives in credential.key next to this file (auto-generated, never committed).
Verification is cryptographic — anyone with the token can check it, no account needed.
NOTE: this is a simulation credential, not a licensed/ accredited qualification.
"""
import os, json, time, hmac, hashlib, base64, secrets

HERE = os.path.dirname(os.path.abspath(__file__))
_KEYFILE = os.path.join(HERE, 'credential.key')
if not os.path.exists(_KEYFILE):
    open(_KEYFILE, 'w').write(secrets.token_hex(32))
_KEY = open(_KEYFILE, 'rb').read().strip()


def _b64e(b): return base64.urlsafe_b64encode(b).rstrip(b'=')
def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def _payload(learner, skill, level, accuracy, evidence, examiners, extras):
    return {
        'id': 'cred-' + secrets.token_hex(8),
        'learner': learner,
        'skill': skill,
        'skill_name': skill.replace('_', ' ').title(),
        'level': level,
        'accuracy': round(accuracy, 4),
        'evidence': evidence or [],
        'examiners': examiners or [],
        'issued': int(time.time()),
        'simulated': True,
    }


def issue(learner, skill, level, accuracy, evidence, examiners, extras):
    """Returns (token, payload_dict). Token = b64(payload).b64(hmac)."""
    pay = _payload(learner, skill, level, accuracy, evidence, examiners, extras)
    body = _b64e(json.dumps(pay, sort_keys=True, separators=(',', ':')).encode())
    sig = _b64e(hmac.new(_KEY, body, hashlib.sha256).digest())
    return (body + b'.' + sig).decode(), pay


def verify(token):
    """Verify a credential token. Returns {'valid': bool, 'payload': {...}, 'error': str}."""
    try:
        body, sig = token.rsplit('.', 1)
        expect = _b64e(hmac.new(_KEY, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig.encode(), expect):
            return {'valid': False, 'error': 'signature mismatch — token was tampered with or issued elsewhere'}
        pay = json.loads(_b64d(body))
        return {'valid': True, 'payload': pay}
    except Exception as e:
        return {'valid': False, 'error': f'malformed token: {e}'}
