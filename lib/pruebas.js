/* Trace Map · herramientas de la COMPILACIÓN DE PRUEBAS.
 * Solo se cargan si config.js trae «pruebas: true» (lo pone el workflow «Compilación de pruebas para iPhone»).
 * La app normal y la web publicada no las cargan nunca.
 *
 * Qué hace:
 *  - Marca la app como «PRUEBAS» (franja arriba) para que no se confunda con la normal.
 *  - Panel 🧪 con el estado del almacén, los tiempos de F_FULLFSYNC y un registro de lo que pasa.
 *  - Cortes en un punto exacto del guardado o de la migración: la app se mata al llegar (TraceStore.morir).
 *  - Disco lleno simulado y error de lectura simulado (una vez, al abrir).
 *  - Progreso sintético (10.000, 100.000 o 1.000.000 de hexágonos) para pruebas de rendimiento.
 *  - Exportar las medidas (sin tus datos) o un volcado completo del almacén.
 */
(function () {
  'use strict';
  const CFG = window.TM_CONFIG || {};
  if (!CFG.pruebas) return;
  const K = 'tm-pruebas-';                       // claves propias en localStorage (no tocan las de la app)
  const ls = { get: k => { try { return localStorage.getItem(K + k); } catch (e) { return null; } },
               set: (k, v) => { try { localStorage.setItem(K + k, v); } catch (e) {} },
               del: k => { try { localStorage.removeItem(K + k); } catch (e) {} } };
  const REG = [];
  const log = t => { const l = new Date().toISOString().slice(11, 23) + ' ' + t; REG.push(l); if (REG.length > 400) REG.shift();
    try { const prev = JSON.parse(ls.get('registro') || '[]'); prev.push(l); ls.set('registro', JSON.stringify(prev.slice(-300))); } catch (e) {} };
  window.__tmPruebasLog = log;
  log('arranque · ' + (CFG.commit || '?'));

  /* ---------- Simulaciones sobre el plugin del iPhone (el motor las aplica al abrir) ---------- */
  const SIM = { lleno: ls.get('lleno') === '1', leerFalla: 0 };
  if (ls.get('leerFalla')) { SIM.leerFalla = 1; ls.del('leerFalla'); log('simulación: el próximo arranque no puede leer (una vez)'); }
  window.__tmEnvolverPlugin = function (P) {
    return {
      put: a => SIM.lleno ? Promise.reject(new Error('No space left on device (simulado)')) : P.put(a),
      append: a => SIM.lleno ? Promise.reject(new Error('No space left on device (simulado)')) : P.append(a),
      get: a => { if (SIM.leerFalla > 0) { SIM.leerFalla--; return Promise.reject(new Error('Simulación: archivo protegido, no se puede leer ahora')); } return P.get(a); },
      info: a => P.info(a), remove: a => P.remove(a), morir: a => P.morir(a),
    };
  };

  /* ---------- Cortes en un punto exacto ---------- */
  const PASOS = ['antes-diario', 'tras-diario', 'tras-copia', 'tras-comprobar', 'tras-vaciar', 'tras-meta', 'mig-tras-copia', 'mig-tras-base', 'mig-tras-vaciar', 'mig-tras-meta'];
  let corte = ls.get('corte'); if (corte) { ls.del('corte'); log('corte armado para este arranque: ' + corte); }
  const morir = async paso => {
    log('CORTE en «' + paso + '»: la app se cierra ahora');
    const P = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.TraceStore;
    try { if (P && P.morir) await P.morir({}); } catch (e) { log('morir no disponible: ' + e); }
    return new Promise(() => {});
  };
  const gancho = nombre => { if (corte && nombre === corte) { const p = corte; corte = null; return morir(p); } };
  let tm;
  Object.defineProperty(window, 'TMStore', { configurable: true, get() { return tm; }, set(v) { tm = v; v._gancho = gancho; } });

  /* ---------- Franja y panel ---------- */
  const css = document.createElement('style');
  css.textContent = `#tmP{position:fixed;left:0;right:0;top:0;z-index:99999;padding:calc(env(safe-area-inset-top) + 2px) 10px 3px;background:#ffcc00;color:#111;font:700 11px/1.3 -apple-system,system-ui,sans-serif;text-align:center;letter-spacing:.02em}
  #tmP button{all:unset;margin-left:8px;padding:1px 8px;border-radius:8px;background:#111;color:#ffcc00;cursor:pointer}
  #tmPP{position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.6);display:none;align-items:flex-end}
  #tmPP.open{display:flex}#tmPP>div{background:#fff;color:#111;width:100%;max-height:88vh;overflow:auto;border-radius:16px 16px 0 0;padding:16px 16px calc(16px + env(safe-area-inset-bottom));font:14px/1.4 -apple-system,system-ui,sans-serif}
  #tmPP h3{margin:14px 0 6px;font-size:15px}#tmPP pre{white-space:pre-wrap;font:11px/1.35 ui-monospace,Menlo,monospace;background:#f3f3f3;padding:8px;border-radius:8px;margin:0}
  #tmPP button{margin:3px 4px 3px 0;padding:8px 10px;border-radius:10px;border:1px solid #bbb;background:#f7f7f7;font:600 13px -apple-system,system-ui}
  #tmPP select{font:14px -apple-system;padding:6px}`;
  document.head.append(css);
  const ui = () => {
    const f = document.createElement('div'); f.id = 'tmP';
    f.innerHTML = `PRUEBA GPS · no es tu Trace Map · ${String(CFG.commit || '').slice(0, 7)}<button id="tmPb">🧪 Panel</button>`;
    document.body.append(f);
    const p = document.createElement('div'); p.id = 'tmPP'; p.innerHTML = '<div id="tmPPin"></div>'; document.body.append(p);
    p.addEventListener('click', e => { if (e.target === p) p.classList.remove('open'); });
    f.querySelector('#tmPb').onclick = () => { pintar(); p.classList.add('open'); };
  };
  if (document.body) ui(); else document.addEventListener('DOMContentLoaded', ui);

  const ms = x => (Math.round(x * 10) / 10) + ' ms';
  const resumenMedidas = () => {
    const M = (tm && tm.medidas) || {}, o = {};
    for (const op in M) { const m = M[op]; o[op] = { llamadas: m.n, media: ms(m.ms / Math.max(1, m.n)), max: ms(m.max),
      'tramos <5/<20/<50/<200/<1000/más ms': m.tramos.join(' / '),
      disco: m.disco.n ? { modo: m.disco.modo, veces: m.disco.n, media: ms(m.disco.ms / m.disco.n), max: ms(m.disco.max) } : '—' }; }
    return o;
  };
  const estado = () => {
    const T = tm || {}, B = window.__TM_BOOT || {};
    return { commit: CFG.commit || '?', motor: T.motor, modo: T.modo, ranura: T._cur, generacion: T._gen, genMax: T._genMax, numero: T._seq,
      entradasDiario: T._jn, bytesDiario: T._jb, copiaPendiente: T.copiaPendiente || null, arranque: { lock: B.lock || '', recuperado: B.recuperado ? (B.recuperado.integridad || 'sí') : '', integridad: B.integridad || '', migrado: !!B.migrado, antiguo: !!B.antiguo },
      info: T.info, simulaciones: { discoLleno: SIM.lleno }, corteArmado: corte || ls.get('corte') || '' };
  };
  const compartir = async (txt, nombre) => {
    try { const f = new File([new Blob([txt], { type: 'text/plain' })], nombre, { type: 'text/plain' });
      if (navigator.canShare && navigator.canShare({ files: [f] })) { await navigator.share({ files: [f] }); return; } } catch (e) { if (e && e.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(txt); alertaSuave('Copiado al portapapeles'); } catch (e) { alertaSuave('No se ha podido exportar'); }
  };
  const alertaSuave = t => { log(t); const d = document.getElementById('tmPmsg'); if (d) d.textContent = t; };

  /* ---------- Registro del GPS (lo escribe la parte nativa, también con el móvil bloqueado; sin coordenadas) ---------- */
  const plug = n => window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins[n];
  const PERMISO = { always: 'Siempre', inuse: 'Al usar la app', denied: 'Denegado', ask: 'Sin preguntar' };
  async function leerGps() {
    const G = plug('TraceGeo'); if (!G) return { resumen: 'El GPS del iPhone no está disponible aquí', texto: '' };
    try {
      const s = await G.status(), r = await G.registro(), o = tm && tm.leerGuardado ? JSON.parse(await tm.leerGuardado() || '{}') : {};
      const hex = Object.values(o.hex || {});
      return { texto: r.texto || '', resumen: [`Versión: ${CFG.commit || '?'}`, `Permiso: ${PERMISO[s.auth] || s.auth}`, `Modo: ${s.mode === 'paint' ? 'pintar' : s.mode === 'places' ? 'solo lugares' : 'apagado'}`,
        `Ahora: ${s.mode === 'off' ? 'GPS apagado' : s.still ? 'quieto, GPS apagado' : 'en marcha'}`, `Puntos sin recoger: ${s.pending}${s.unsaved ? ' (¡no se pueden guardar!)' : ''}`,
        `Guardado: ${hex.length} hexágonos, ${hex.reduce((a, b) => a + b, 0)} visitas, ${(o.km || 0).toFixed(2)} km`].join('\n') };
    } catch (e) { return { resumen: 'No se ha podido leer el GPS: ' + (e && e.message || e), texto: '' }; }
  }
  async function pintarGps() {
    const g = await leerGps(), el = document.getElementById('tmPgps'); if (!el) return;
    el.textContent = g.resumen + '\n\n' + (g.texto.trim().split('\n').slice(-40).reverse().join('\n') || 'Registro vacío') + '\n(lo más reciente, arriba)';
  }

  function pintar() {
    const el = document.getElementById('tmPPin');
    el.innerHTML = `<b>Panel de pruebas</b> <span id="tmPmsg" style="color:#a60"></span>
      <h3>GPS</h3><pre id="tmPgps">Leyendo…</pre>
      <div><button data-p="gps">Actualizar</button><button data-p="gpsexp">Enviar registro del GPS</button><button data-p="golpe">Cerrar la app de golpe</button><button data-p="gpsborrar">Empezar registro nuevo</button></div>
      <h3>Estado del almacén</h3><pre>${esc(JSON.stringify(estado(), null, 1))}</pre>
      <h3>Tiempos del plugin (ida y vuelta) y de forzar al disco</h3><pre>${esc(JSON.stringify(resumenMedidas(), null, 1))}</pre>
      <h3>Cortar la app en un punto exacto</h3>
      <select id="tmPpaso">${PASOS.map(p => `<option>${p}</option>`).join('')}</select>
      <div><button data-p="armar">Armar para el próximo guardado</button><button data-p="armarcopia">Armar y forzar copia completa</button><button data-p="armarArranque">Armar para el próximo arranque (migración)</button><button data-p="guardar">Guardar ahora</button></div>
      <h3>Simulaciones</h3>
      <div><button data-p="lleno">${SIM.lleno ? 'Quitar disco lleno' : 'Simular disco lleno'}</button><button data-p="leer">Error de lectura en el próximo arranque</button></div>
      <h3>Progreso sintético (sustituye el progreso de ESTA app de pruebas)</h3>
      <div><button data-p="sint" data-n="10000">10.000 hexágonos</button><button data-p="sint" data-n="100000">100.000</button><button data-p="sint" data-n="1000000">1.000.000</button></div>
      <h3>Exportar</h3>
      <div><button data-p="medidas">Medidas y registro (sin tus datos)</button><button data-p="volcado">Volcado completo del almacén</button></div>
      <h3>Registro</h3><pre>${esc(REG.slice(-60).join('\n'))}</pre>
      <div><button data-p="cerrar">Cerrar</button></div>`;
    pintarGps();
    el.onclick = async e => {
      const b = e.target.closest('[data-p]'); if (!b) return; const k = b.dataset.p, paso = el.querySelector('#tmPpaso').value;
      if (k === 'cerrar') { document.getElementById('tmPP').classList.remove('open'); return; }
      if (k === 'gps') { pintarGps(); return; }
      if (k === 'gpsexp') { const g = await leerGps(); await compartir(g.resumen + '\n\n' + g.texto, `Registro GPS ${Date.now()}.txt`); return; }
      if (k === 'golpe') { if (confirm('La app se cerrará de golpe, como si la cerrase iOS. ¿Seguir?')) await morir('cierre pedido desde el panel'); return; }
      if (k === 'gpsborrar') { const G = plug('TraceGeo'); if (G && confirm('¿Borrar el registro del GPS y empezar otro? El mapa no cambia.')) { try { await G.registroBorrar(); } catch (e) { alertaSuave('No se ha podido borrar'); } pintarGps(); } return; }
      if (k === 'armar' || k === 'armarcopia') { if (paso.startsWith('mig-')) { alertaSuave('Los pasos de migración se arman para el próximo arranque'); return; }
        corte = paso; log('corte armado: ' + paso + (k === 'armarcopia' ? ' (con copia completa)' : '')); if (k === 'armarcopia' && tm) tm._forzar = true;
        alertaSuave('Armado: haz un cambio (camina, cambia el nombre) o pulsa «Guardar ahora»'); return; }
      if (k === 'armarArranque') { ls.set('corte', paso); alertaSuave('Armado para el próximo arranque: cierra y vuelve a abrir la app'); return; }
      if (k === 'guardar') { dispatchEvent(new Event('pagehide')); alertaSuave('Guardado pedido'); return; }
      if (k === 'lleno') { SIM.lleno = !SIM.lleno; ls.set('lleno', SIM.lleno ? '1' : ''); log('disco lleno simulado: ' + SIM.lleno); pintar(); return; }
      if (k === 'leer') { ls.set('leerFalla', '1'); alertaSuave('El próximo arranque no podrá leer (una vez). Cierra y abre la app.'); return; }
      if (k === 'medidas') { await compartir(JSON.stringify({ estado: estado(), medidas: resumenMedidas(), registro: JSON.parse(ls.get('registro') || '[]') }, null, 1), `TM pruebas medidas ${Date.now()}.txt`); return; }
      if (k === 'volcado') { const v = tm && tm.volcado ? await tm.volcado() : null; if (!v) { alertaSuave('Sin volcado'); return; } await compartir(v, `TM pruebas volcado ${Date.now()}.txt`); return; }
      if (k === 'sint') { await sintetico(+b.dataset.n); return; }
    };
  }
  const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);

  /* ---------- Progreso sintético realista: paseos por varias ciudades, visitas repetidas, lugares y días ---------- */
  async function sintetico(n) {
    if (!window.h3) { alertaSuave('h3 no está cargado'); return; }
    if (!confirm(`¿Sustituir el progreso de esta app de PRUEBAS por ${n.toLocaleString('es-ES')} hexágonos sintéticos? (Antes se guarda aparte el actual)`)) return;
    alertaSuave('Generando…'); await new Promise(r => setTimeout(r, 30));
    const t0 = performance.now(), ciudades = [[40.4168, -3.7038], [41.3874, 2.1686], [39.4699, -0.3763], [37.3891, -5.9845], [48.8566, 2.3522], [38.7223, -9.1393], [51.5072, -0.1276], [41.9028, 12.4964], [52.52, 13.405], [45.4642, 9.19]];
    const hex = {}; let la, ln, k = 0, seed = 12345; const rnd = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff;
    while (Object.keys(hex).length < n && k < n * 4) {
      if (k % 400 === 0) { const c = ciudades[Math.floor(rnd() * ciudades.length)]; la = c[0] + (rnd() - .5) * .6; ln = c[1] + (rnd() - .5) * .8; }
      la += (rnd() - .5) * .004; ln += (rnd() - .5) * .005; k++;
      const c = h3.latLngToCell(la, ln, 9); hex[c] = (hex[c] || 0) + (rnd() < .15 ? 1 + Math.floor(rnd() * 30) : 1);
      if (k % 20000 === 0) await new Promise(r => setTimeout(r, 0));
    }
    const hoy = new Date(), days = {}; for (let d = 0; d < 400; d++) { const x = new Date(hoy - d * 864e5), key = x.getFullYear() + '-' + String(x.getMonth() + 1).padStart(2, '0') + '-' + String(x.getDate()).padStart(2, '0'); days[key] = { h: Math.floor(rnd() * 80), km: Math.round(rnd() * 120) / 10, ch: 0, rv: 0, m: Math.floor(rnd() * 3), v: Math.floor(rnd() * 120) }; }
    const S = { v: 4, name: 'Sintético ñ 🌍 José', color: '#2e5bff', hex, hr: 9, mons: {}, ci: { ES: Date.now() - 9e9, FR: Date.now() - 8e9, PT: Date.now() - 7e9, GB: Date.now() - 6e9, IT: Date.now() - 5e9, DE: Date.now() - 4e9 },
      xp: n * 5 + 12345.5, km: Math.round(n * 0.35), days, streak: 3, best: 40, last: Object.keys(days)[0], ach: {}, claimed: {}, chests: {}, flights: 12, pos: [40.4168, -3.7038], seen: 1, friends: {}, uid: 'pruebas' + n, gm: 'paint' };
    const txt = JSON.stringify(S);
    log(`sintético: ${Object.keys(hex).length} hexágonos, ${(txt.length / 1e6).toFixed(1)} MB, generado en ${Math.round(performance.now() - t0)} ms`);
    const bk = document.querySelector('#bk');
    if (!bk) { alertaSuave('Abre la pestaña «Yo» y despliega «Ajustes», y vuelve a pulsar'); return; }
    document.getElementById('tmPP').classList.remove('open');
    bk.value = txt; const ld = document.querySelector('[data-a=load]'); const t1 = performance.now(); ld.click();
    log('«Cargar» pulsado: confirma en la ventana de la app; tiempo desde aquí ' + Math.round(performance.now() - t1) + ' ms');
  }
})();
