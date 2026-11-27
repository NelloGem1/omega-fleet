#!/usr/bin/env python3
"""OMEGA fleet watchdog — Windows-native butler replacement.
Checks core services every 60s, restarts dead ones.
Runs hidden via pythonw. Log: watchdog.log"""
import os, subprocess, sys, time, urllib.request, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'watchdog.log')
PYW = r'C:\Users\neilh\AppData\Local\Programs\Python\Python312\pythonw.exe'
NODE = r'C:\Program Files\nodejs\node.exe'
PHP = r'C:\Users\neilh\AppData\Local\Microsoft\WinGet\Packages\PHP.PHP.8.4_Microsoft.Winget.Source_8wekyb3d8bbwe\php.exe'
DVWA = r'C:\Users\neilh\omega_labs\dvwa'
JUICE = r'C:\Users\neilh\omega_labs\juice-shop\juice-shop_20.4.0-SNAPSHOT'

# name, port, health path, cwd, command(list)
SERVICES = [
    ('gateway',    8088, '/healthz', HERE, [PYW, os.path.join(HERE, 'gateway.py')]),
    ('whiteboard', 8901, '/health',  os.path.join(HERE, 'whiteboard'), [PYW, os.path.join(HERE, 'whiteboard', 'server.py')]),
    ('juice',      3000, '/',        JUICE, [NODE, 'build/app.js']),
    ('dvwa',       4280, '/',        DVWA,  [PHP, '-S', '127.0.0.1:4280', '-t', DVWA]),
    ('proof',      8902, '/health',  os.path.join(HERE, 'proof'), [PYW, os.path.join(HERE, 'proof', 'server.py')]),
    ('intel',      8903, '/health',  os.path.join(HERE, 'intel'), [PYW, os.path.join(HERE, 'intel', 'server.py')]),
    ('foundry',    8904, '/health',  os.path.join(HERE, 'foundry'), [PYW, os.path.join(HERE, 'foundry', 'server.py')]),
    ('orchestrator', 8905, '/health', HERE, [PYW, os.path.join(HERE, 'orchestrator.py')]),
    ('lean',       8906, '/health',  os.path.join(HERE, 'lean'), [PYW, os.path.join(HERE, 'lean', 'server.py')]),
    ('cinema',     8907, '/health',  os.path.join(HERE, 'cinema'), [PYW, os.path.join(HERE, 'cinema', 'server.py')]),
    ('vision',     8908, '/health',  os.path.join(HERE, 'vision'), [PYW, os.path.join(HERE, 'vision', 'server.py')]),
    ('wallet',     8909, '/health',  os.path.join(HERE, 'wallet'), [PYW, os.path.join(HERE, 'wallet', 'server.py')]),
    ('store',      8910, '/health',  os.path.join(HERE, 'store'), [PYW, os.path.join(HERE, 'store', 'server.py')]),
    ('bank',       8911, '/health',  os.path.join(HERE, 'bank'), [PYW, os.path.join(HERE, 'bank', 'server.py')]),
    ('inner_fire', 8912, '/health',  os.path.join(HERE, 'inner_fire'), [PYW, os.path.join(HERE, 'inner_fire', 'server.py')]),
    ('collab',     8914, '/health',  os.path.join(HERE, 'collab'), [PYW, os.path.join(HERE, 'collab', 'server.py')]),
]

def log(msg):
    line = f"[{datetime.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass

def up(port, path='/'):
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2)
        return True
    except Exception:
        return False

def main():
    log('watchdog online — guarding ' + ', '.join(s[0] for s in SERVICES))
    while True:
        for name, port, path, cwd, cmd in SERVICES:
            if not up(port, path):
                log(f'{name} DOWN on :{port} — restarting')
                try:
                    subprocess.Popen(cmd, cwd=cwd,
                                     creationflags=0x00000008)  # DETACHED
                except Exception as e:
                    log(f'{name} start failed: {e}')
                time.sleep(3)
        time.sleep(60)

if __name__ == '__main__':
    main()
