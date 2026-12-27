#!/usr/bin/env python3
"""
Prepara la carpeta que el PC ofrecerá por Tailscale para instalar «Trace PRUEBA GPS». NO enciende ningún servidor.
La dirección del PC se pasa a mano y solo queda en la carpeta de salida, nunca en el repositorio.

    python3 -I preparar-instalacion.py <archivo.ipa> <commit> https://<pc>.<red>.ts.net:8443 <carpeta de salida, nueva>
"""
import hashlib, html, importlib.util, os, plistlib, re, shutil, sys, urllib.parse
sys.dont_write_bytecode = True
sp = importlib.util.spec_from_file_location('i', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'comprobar-ipa-firmada.py'))
i = importlib.util.module_from_spec(sp); sp.loader.exec_module(i)
PUERTO = 8443   # el 443 es el de «Trace PRUEBA»: con otro puerto son sitios distintos y no se mezclan sus datos

def preparar(ipa, commit, base, salida):
    base = base.rstrip('/')
    if not re.fullmatch(r'https://[a-z0-9-]+\.[a-z0-9-]+\.ts\.net:%d' % PUERTO, base): raise ValueError(f'la dirección debe ser https://….ts.net:{PUERTO}')
    if os.path.exists(salida): raise ValueError('la carpeta de salida ya existe')
    F, I = i.revisar(ipa, commit)
    if F: raise ValueError('la .ipa no es válida: ' + '; '.join(F))
    n = re.sub(r'\D', '', I['compilacion']) or '0'; app, man = f'TracePruebaGPS-{n}.ipa', f'instalar-{n}.plist'
    os.makedirs(salida); shutil.copyfile(ipa, os.path.join(salida, app))
    m = {'items': [{'assets': [{'kind': 'software-package', 'url': f'{base}/{app}'}],
                    'metadata': {'bundle-identifier': i.c.PRUEBA, 'bundle-version': I['version'], 'kind': 'software', 'title': i.c.NOMBRE}}]}
    with open(os.path.join(salida, man), 'wb') as h: plistlib.dump(m, h)
    enlace = 'itms-services://?action=download-manifest&url=' + urllib.parse.quote(f'{base}/{man}', safe='')
    with open(os.path.join(salida, 'index.html'), 'w', encoding='utf-8') as h: h.write(f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Instalar Trace PRUEBA GPS</title><style>body{{font:18px/1.5 -apple-system,sans-serif;margin:0;padding:32px 24px;max-width:32em;color:#111;background:#fff}}h1{{font-size:26px;line-height:1.2;margin:0 0 12px}}a{{display:block;margin:28px 0;padding:18px;text-align:center;font-weight:600;color:#111;background:#ffcc00;border-radius:12px;text-decoration:none}}small{{color:#555;overflow-wrap:anywhere}}</style>
<h1>Trace PRUEBA GPS</h1><p>App de pruebas, separada de tu Trace Map. Empieza vacía.</p><p>Al pulsar, el iPhone preguntará si quieres instalarla. Después vuelve a la pantalla de inicio: el icono lleva una banda amarilla con «GPS».</p>
<a href="{html.escape(enlace)}">Instalar</a><small>Versión {html.escape(I['version'])} ({html.escape(I['compilacion'])}) · {commit[:7]} · el permiso caduca el {I['caduca']}</small></html>
''')
    s = {x: hashlib.sha256(open(os.path.join(salida, x), 'rb').read()).hexdigest() for x in (app, man, 'index.html')}
    return s, enlace
if __name__ == '__main__':
    if len(sys.argv) != 5: sys.exit('faltan datos')
    try: S, _ = preparar(*sys.argv[1:])
    except ValueError as e: sys.exit('NO PREPARADO: ' + str(e))
    for n, h in S.items(): print(h, n)
