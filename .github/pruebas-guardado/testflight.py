#!/usr/bin/env python3
"""
Ensaya testflight.yml entero con xcodebuild y codesign IMITADOS y secretos inventados, sobre el código real de esta rama.
NO compila, NO firma y NO habla con Apple. Comprueba el orden, que nada sensible sale al registro público, que se detiene
antes de subir si algo no cuadra y que las comprobaciones detectan versiones equivocadas.
"""
import sys; sys.dont_write_bytecode = True
import datetime, importlib.util, json, os, plistlib, re, shutil, subprocess, tempfile, yaml
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); ok = []
def C(t, b, d=''): ok.append(bool(b)); print(f"{'CORRECTO' if b else 'FALLA   '}  {t}{'' if b else '  — ' + str(d)[:300]}", flush=True)
Y = yaml.safe_load(open(R + '/.github/workflows/testflight.yml', encoding='utf-8')); job = Y['jobs']['testflight']; P = job['steps']; COMMIT = job['env']['COMMIT']; COMP = '7.1'; ON = Y.get('on', Y.get(True))
FALSO = r'''#!/usr/bin/env python3
import datetime, json, os, plistlib, shutil, sys, zipfile
a = sys.argv[1:]; v = lambda k: a[a.index(k) + 1]; fa = os.environ.get('F_FALLA', ''); open(os.environ['F_LOG'], 'a').write(' '.join(a) + '\n'); print('xcodebuild imitado', *([os.environ.get('TEAM', ''), 'cuenta-inventada@correo'] if 'archive' not in a else []))
if 'archive' in a:
    assert 'CODE_SIGNING_ALLOWED=NO' in a and '-authenticationKeyPath' not in a and '-allowProvisioningUpdates' not in a
    S = os.environ['SRC']; d = v('-archivePath') + '/Products/Applications/App.app'; os.makedirs(d)
    p = plistlib.load(open(S + '/app/ios/App/App/Info.plist', 'rb')); p['CFBundleIdentifier'] = 'com.tracemapapp.app'; p['CFBundleVersion'] = [x for x in a if x.startswith('CURRENT_PROJECT_VERSION=')][0].split('=')[1]; p['CFBundleShortVersionString'] = '1.0'
    plistlib.dump(p, open(d + '/Info.plist', 'wb')); shutil.copy(S + '/app/ios/App/App/PrivacyInfo.xcprivacy', d); shutil.copy(S + '/app/capacitor.config.json', d); shutil.copytree(S + '/app/www', d + '/public')
    if fa == 'vieja': open(d + '/public/map/fronteras.json', 'a').write(' ')
else:
    assert os.path.isfile(v('-authenticationKeyPath')); o = plistlib.load(open(v('-exportOptionsPlist'), 'rb')); assert o['method'] == 'app-store-connect' and o['testFlightInternalTestingOnly'] is True and o['teamID'] == os.environ['TEAM'], o
    if o['destination'] == 'upload':
        if fa == 'subir': print('error: no suitable application records were found'); sys.exit(70)
        open(os.environ['F_LOG'], 'a').write('SUBIDA\n'); sys.exit(0)
    if fa == 'firmar': print('error: Cloud signing permission error'); sys.exit(70)
    d = v('-archivePath') + '/Products/Applications/App.app'; os.makedirs(v('-exportPath')); T = os.environ['TEAM']; e = {'application-identifier': T + '.com.tracemapapp.app', 'get-task-allow': False, 'beta-reports-active': True}
    m = {'TeamIdentifier': [T], 'Entitlements': e, 'ExpirationDate': datetime.datetime.now() + datetime.timedelta(days=300)}
    if fa == 'adhoc': m['ProvisionedDevices'] = ['UDID']; del e['beta-reports-active']
    z = zipfile.ZipFile(v('-exportPath') + '/App.ipa', 'w'); z.writestr('Payload/App.app/embedded.mobileprovision', b'\x30\x82' + plistlib.dumps(m)); z.writestr('Payload/App.app/_CodeSignature/CodeResources', 'x')
    for b, _, fs in os.walk(d):
        for x in fs: z.write(f'{b}/{x}', 'Payload/App.app/' + os.path.relpath(f'{b}/{x}', d))
    z.close()
'''
CLAVE = subprocess.run('openssl ecparam -genkey -name prime256v1 -noout | openssl pkcs8 -topk8 -nocrypt', shell=True, capture_output=True, text=True).stdout
SEC = {'APPLE_TEAM_ID': 'EQUIPOINV1', 'ASC_KEY_ID': 'CLAVEINV01', 'ASC_ISSUER_ID': '12345678-1234-1234-1234-1234567890ab', 'ASC_KEY_P8': CLAVE, 'ESRI_KEY_IOS': 'AAPTinventada0123456789secreta'}
SENS = ['EQUIPOINV1', 'CLAVEINV01', '12345678-1234', 'BEGIN PRIVATE', 'inventada0123', 'cuenta-inventada']
def ensayo(subir, falla='', quita=()):
    """Ejecuta los pasos en orden, respetando los «if», como lo haría GitHub."""
    T = tempfile.mkdtemp(prefix='tm-tf-'); W = T + '/repo'; os.makedirs(W); shutil.copytree(R + '/.github', W + '/.github'); os.makedirs(T + '/bin'); os.makedirs(T + '/rt')
    subprocess.run(['git', '-C', R, 'worktree', 'add', '-q', '--detach', W + '/codigo', COMMIT], check=True, capture_output=True)
    for n, s in {'xcodebuild': FALSO, 'codesign': '#!/bin/sh\nexit 0\n', 'brew': '#!/bin/sh\nexit 0\n'}.items(): open(f'{T}/bin/{n}', 'w').write(s); os.chmod(f'{T}/bin/{n}', 0o755)
    subprocess.run(['age-keygen', '-o', T + '/k.txt'], capture_output=True); open(W + '/.github/scripts/entrega-pruebas.pub', 'w').write(subprocess.run(['age-keygen', '-y', T + '/k.txt'], capture_output=True, text=True).stdout)
    open(T + '/env', 'w').close(); sec = {k: v for k, v in SEC.items() if k not in quita}; usados = set(); pub, mal, hechos, firma = '', False, [], None
    def exp(s):
        def f(m):
            x = m[1].strip()
            if x.startswith('secrets.'): usados.add(x[8:]); return sec.get(x[8:], '')
            return {'github.run_number': '7', 'github.run_attempt': '1', 'env.SRC': W + '/codigo', "inputs.subir && '--con-satelite' || ''": '--con-satelite' if subir else ''}[x]
        return re.sub(r'\$\{\{(.*?)\}\}', f, str(s))
    for p in P:
        i = str(p.get('if', '')); va = {'': not mal, '${{ inputs.subir }}': subir and not mal, '${{ !inputs.subir }}': not subir and not mal, 'always()': True}.get(i)
        if va is None: va = firma is not None
        n = p.get('name', '')
        if not va or 'run' not in p or n in ('Usar Xcode 26',) or n.startswith('Comprobar la clave del satélite'):
            if va and n.startswith('Comprobar la clave del satélite'): hechos.append(n)
            continue
        e = {**os.environ, 'PATH': T + '/bin:' + os.environ['PATH'], 'RUNNER_TEMP': T + '/rt', 'GITHUB_WORKSPACE': W, 'GITHUB_ENV': T + '/env', 'COMMIT': COMMIT, 'COMPILACION': COMP, 'F_LOG': T + '/log', 'F_FALLA': falla, **{k: exp(v) for k, v in p.get('env', {}).items()}}
        for l in open(T + '/env').read().splitlines(): k, _, v = l.partition('='); e[k] = v
        run = exp(p['run']) if 'npm ci' not in p['run'] else 'node copy-www.js'
        q = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', run], cwd=exp(p.get('working-directory', W)), env=e, capture_output=True, text=True); pub += f'## {n}\n' + q.stdout + q.stderr; hechos.append(n)
        if p.get('id') == 'firma': firma = 'failure' if q.returncode else 'success'
        if q.returncode: mal = True
    ord_ = open(T + '/log').read() if os.path.exists(T + '/log') else ''; clave = os.path.exists(T + '/rt/keys'); reg = ''
    if os.path.exists(T + '/rt/registro.age'):
        subprocess.run(['bash', W + '/.github/scripts/descifrar-entrega.sh', T + '/rt/registro.age', T + '/k.txt', T + '/ab'], capture_output=True); q = T + '/ab/registro-firma.txt'; reg = open(q).read() if os.path.exists(q) else ''
    subprocess.run(['git', '-C', R, 'worktree', 'remove', '--force', W + '/codigo'], capture_output=True); shutil.rmtree(T, ignore_errors=True)
    return dict(mal=mal, pub=pub, hechos=hechos, orden=ord_, clave=clave, reg=reg, usados=usados)
C('Solo se lanza a mano y por defecto no sube', list(ON) == ['workflow_dispatch'] and ON['workflow_dispatch']['inputs']['subir']['default'] is False)
C('El commit fijado es el mismo en los dos sitios y existe', next(p for p in P if p.get('with', {}).get('path') == 'codigo')['with']['ref'] == COMMIT and subprocess.run(['git', '-C', R, 'cat-file', '-e', COMMIT]).returncode == 0)
d = subprocess.run(['git', '-C', R, 'diff', '--name-only', COMMIT, 'HEAD'], capture_output=True, text=True).stdout.split(); C('Después de ese commit solo cambian recetas y pruebas, no la app', all(x.startswith('.github/') for x in d), d)
r = ensayo(False); C('Sin subir: compila, mira dentro y termina bien', not r['mal'] and 'satélite: no' in r['pub'], r['pub'][-400:]); C('Sin subir: no usa ningún secreto, ni firma, ni sube', not r['usados'] and 'exportArchive' not in r['orden'] and 'SUBIDA' not in r['orden'], r['usados'])
r = ensayo(True); C('Subiendo: encaja de principio a fin', not r['mal'] and 'OK: subida la compilación 7.1' in r['pub'], r['pub'][-500:] + r['reg'][-600:]); C('Comprueba la app firmada ANTES de subirla', 'firmada para TestFlight' in r['reg'] and r['orden'].count('exportArchive') == 2 and r['orden'].strip().endswith('SUBIDA'))
C('Nada sensible en el registro público', not [x for x in SENS if x in r['pub']], [x for x in SENS if x in r['pub']]); C('La clave de Apple se borra y no pide registrar aparatos', not r['clave'] and 'DeviceRegistration' not in r['orden']); C('Comprueba antes la clave del satélite', any('satélite del iPhone' in h for h in r['hechos']))
for t, k, txt in [('Apple no deja firmar', 'firmar', 'Cloud signing permission'), ('la firma no es de TestFlight', 'adhoc', 'no es un perfil de App Store'), ('la ficha de la app no existe en Apple', 'subir', 'no suitable application records')]:
    r = ensayo(True, k); C(f'Si {t}: se detiene, no sube, borra la clave y el motivo sale solo cifrado', r['mal'] and 'SUBIDA' not in r['orden'] and not r['clave'] and txt in r['reg'] and txt not in r['pub'] and 'Ha fallado al' in r['pub'] and not any(x in r['pub'] for x in SENS), r['pub'][-300:] + r['reg'][-300:])
r = ensayo(True, 'vieja'); C('Si algún archivo de dentro no es el del código: se detiene antes de firmar', r['mal'] and 'fronteras.json no es igual' in r['pub'] and 'exportArchive' not in r['orden'], r['pub'][-300:])
r = ensayo(True, quita=('ASC_KEY_P8',)); C('Si falta un dato: lo dice por su nombre y no compila', r['mal'] and 'ASC_KEY_P8 falta' in r['pub'] and not r['orden'])
r = ensayo(True, quita=('ESRI_KEY_IOS',)); C('Si falta la clave del satélite: se detiene antes de firmar', r['mal'] and 'clave del satélite falta' in r['pub'] and 'exportArchive' not in r['orden'], r['pub'][-300:])
print(f'\nEnsayo de TestFlight: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
