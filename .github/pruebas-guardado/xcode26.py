#!/usr/bin/env python3
"""
usar-xcode26.sh con un Xcode IMITADO que, como el de verdad, se cae (código 134) si le cierran la salida a medias.
Usa una carpeta temporal en lugar de /Applications. No es un Mac.

    python3 xcode26.py [otro usar-xcode26.sh]
"""
import os, subprocess, sys, tempfile
G = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'usar-xcode26.sh')
T = tempfile.mkdtemp(prefix='tm-xcode-'); ok = []
FALSO = r'''#!/usr/bin/env python3
import os, signal, sys, time
signal.signal(signal.SIGPIPE, signal.SIG_IGN)
v, sdk, espera, sale = os.environ['F_V'], os.environ['F_SDK'], float(os.environ['F_ESPERA']), int(os.environ['F_SALE'])
try:
    if '-version' in sys.argv: ls = [f'Xcode {v}', 'Build version 17A000']
    else: ls = ['iOS SDKs:', f'\tiOS {sdk}\t-sdk iphoneos{sdk}', 'macOS SDKs:', '\tmacOS 26.0\t-sdk macosx26.0']
    for l in ls: os.write(1, (l + '\n').encode()); time.sleep(espera)
except BrokenPipeError: os.abort()
sys.exit(sale)
'''
os.makedirs(T + '/bin'); os.makedirs(T + '/Apps')
for n, s in {'xcodebuild': FALSO, 'sudo': '#!/bin/sh\nexit 0\n'}.items(): open(f'{T}/bin/{n}', 'w').write(s); os.chmod(f'{T}/bin/{n}', 0o755)
g = open(G, encoding='utf-8').read().replace('/Applications/', T + '/Apps/'); open(T + '/g.sh', 'w').write(g)
def run(v='26.0.1', sdk='26.0', espera=.05, sale=0, apps=('Xcode_16.4.app', 'Xcode_26.0.1.app')):
    for d in os.listdir(T + '/Apps'): os.rmdir(f'{T}/Apps/{d}')
    for d in apps: os.mkdir(f'{T}/Apps/{d}')
    return subprocess.run(['bash', T + '/g.sh'], capture_output=True, text=True, env={**os.environ, 'PATH': T + '/bin:' + os.environ['PATH'], 'F_V': v, 'F_SDK': sdk, 'F_ESPERA': str(espera), 'F_SALE': str(sale)})
def C(t, b, d=''): ok.append(bool(b)); print(f"{'CORRECTO' if b else 'FALLA   '}  {t}{'  — ' + str(d) if d else ''}")
rs = [run() for _ in range(20)]; bien = sum(r.returncode == 0 for r in rs); C('Xcode tarda en escribir la segunda línea: 20 de 20 veces bien', bien == 20, f'{bien} de 20; códigos {sorted({r.returncode for r in rs})}')
C('Dice la versión y el SDK correctos', 'Usando Xcode 26.0.1 ' in rs[0].stdout and 'SDK de iPhone: iphoneos26.0' in rs[0].stdout)
r = run(apps=('Xcode_16.4.app',)); C('Sin Xcode 26 se detiene', r.returncode == 1 and 'no tiene Xcode 26' in r.stdout)
r = run(v='16.4', espera=0); C('Si se usa otro Xcode se detiene', r.returncode == 1)
r = run(sdk='18.5', espera=0); C('Con un SDK antiguo se detiene', r.returncode == 1 and 'SDK de iOS 26' in r.stdout)
r = run(sale=3, espera=0); C('Si Xcode falla de verdad, no se oculta', r.returncode != 0 and 'OK  Xcode' not in r.stdout)
print(f'\nElegir Xcode: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
