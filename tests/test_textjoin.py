#!/usr/bin/env python3
"""TEXT CONTINUITY tests — runs the Node suite for textjoin.js."""
import os, sys, subprocess, json

HERE = os.path.dirname(os.path.abspath(__file__))
CAP = os.path.join(HERE, '..', 'capture')

def main():
    r = subprocess.run(['node', os.path.join(CAP, 'test_textjoin.js')],
                       capture_output=True, text=True, timeout=60)
    out = (r.stdout or '') + (r.stderr or '')
    print(out)
    ok = r.returncode == 0 and '0 FAIL' in out
    # persist evidence
    ev = {'ts': __import__('time').time(), 'suite': 'textjoin',
          'pass': ok, 'output_tail': out.strip().split('\n')[-3:]}
    os.makedirs(os.path.join(CAP, 'out'), exist_ok=True)
    json.dump(ev, open(os.path.join(CAP, 'out', 'test_evidence.json'), 'w'), indent=1)
    print('EVIDENCE ->', os.path.join(CAP, 'out', 'test_evidence.json'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main())
