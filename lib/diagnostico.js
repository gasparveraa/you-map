/* Trace Map · apartado «Prueba» de las versiones de TestFlight.
 * Solo se carga si config.js trae «diagnostico: true» (lo pone .github/scripts/preparar-testflight.py). La versión de la App Store no lo lleva.
 *
 * Añade un apartado dentro de Ajustes con el registro del GPS: cuándo se enciende y se apaga, si iOS ha despertado la app, si el móvil
 * estaba bloqueado, el permiso y la batería. SIN coordenadas ni nombres. No simula nada, no cambia el progreso y no envía nada solo:
 * el registro únicamente sale del móvil si se pulsa «Enviar registro».
 */
(function () {
  'use strict';
  const CFG = window.TM_CONFIG || {};
  if (CFG.diagnostico !== true || CFG.pruebas) return;
  const plug = n => window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins[n];
  const PERMISO = { always: 'Siempre', inuse: 'Al usar la app', denied: 'Denegado', ask: 'Sin preguntar' };
  let ultimo = '';
  async function leer() {
    const G = plug('TraceGeo'); if (!G) return { resumen: 'El GPS del iPhone no está disponible aquí', texto: '' };
    try {
      const s = await G.status(), r = await G.registro(), T = window.TMStore, o = T && T.leerGuardado ? JSON.parse(await T.leerGuardado() || '{}') : {}, h = Object.values(o.hex || {});
      return { texto: (r && r.texto) || '', resumen: [`Versión: ${String(CFG.commit || '?').slice(0, 7)} (${CFG.compilacion || '?'})`, `Permiso: ${PERMISO[s.auth] || s.auth}`,
        `GPS que usa la app: ${typeof TG !== 'undefined' && TG ? 'el del iPhone' : '¡el del navegador! (no funciona bloqueado)'}`, `Modo: ${s.mode === 'paint' ? 'pintar' : s.mode === 'places' ? 'solo lugares' : 'apagado'}`, `Ahora: ${s.mode === 'off' ? 'GPS apagado' : s.still ? 'quieto, en reposo' : 'en marcha'}`,
        `Puntos sin recoger: ${s.pending}${s.unsaved ? ' (¡no se pueden guardar!)' : ''}`, `Guardado: ${h.length} hexágonos, ${h.reduce((a, b) => a + b, 0)} visitas, ${(o.km || 0).toFixed(2)} km, ${Object.keys(o.ci || {}).length} países`].join('\n') };
    } catch (e) { return { resumen: 'No se ha podido leer el registro: ' + (e && e.message || e), texto: '' }; }
  }
  const di = t => { const m = document.getElementById('tmDmsg'); if (m) m.textContent = t; };
  async function pinta() {
    const g = await leer(), p = document.getElementById('tmDtxt'); if (!p) return;
    p.textContent = g.resumen + '\n\n' + (g.texto.trim().split('\n').slice(-40).reverse().join('\n') || 'Registro vacío') + '\n(lo más reciente, arriba)';
  }
  async function enviar() {
    const g = await leer(); ultimo = g.resumen + '\n\n' + g.texto;
    try { const f = new File([ultimo], `Registro GPS ${new Date().toISOString().slice(0, 16).replace(/[T:]/g, '-')}.txt`, { type: 'text/plain' });
      if (navigator.canShare && navigator.canShare({ files: [f] })) { await navigator.share({ files: [f] }); return; } } catch (e) { if (e && e.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(ultimo); di('Copiado: pégalo donde quieras'); } catch (e) { di('No se ha podido enviar'); }
  }
  function poner() {
    const aj = document.querySelector('#sheetIn [data-a=copy]'), d = aj && aj.closest('details'); if (!d || d.querySelector('#tmD')) return;
    const x = document.createElement('div'); x.className = 'set'; x.id = 'tmD';
    x.innerHTML = '<b>Prueba de TestFlight</b><p>Registro del GPS para comprobar que funciona con el móvil bloqueado. No guarda por dónde vas y no se envía solo.</p>'
      + '<div class="acts"><button class="btn alt" data-d="ver">Ver registro</button><button class="btn alt" data-d="env">Enviar registro</button></div>'
      + '<p id="tmDmsg" role="status"></p><pre id="tmDtxt" hidden style="white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.4 ui-monospace,Menlo,monospace;max-height:50vh;overflow:auto;margin:8px 0 0"></pre>';
    x.addEventListener('click', e => { const b = e.target.closest('[data-d]'); if (!b) return; e.stopPropagation();
      if (b.dataset.d === 'ver') { document.getElementById('tmDtxt').hidden = false; pinta(); } else enviar(); });
    d.append(x);
  }
  const mira = () => { const s = document.getElementById('sheetIn'); if (!s) return false; new MutationObserver(poner).observe(s, { childList: true, subtree: true }); poner(); return true; };
  if (!mira()) document.addEventListener('DOMContentLoaded', mira);
})();
