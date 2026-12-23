/* Trace Map · Almacén seguro (etapa 2 + correcciones de la auditoría)
 *
 * Dónde se guarda:
 *   - iPhone (app): archivos propios en Application Support/TraceMap (plugin nativo TraceStore).
 *   - Web: IndexedDB (base de datos «tracemap-almacen»).
 *   - Si ninguno de los dos está disponible: se sigue con localStorage (youmap-v1), como en la etapa 1.
 *
 * Cómo se guarda:
 *   - Dos copias completas, A y B, con cabecera: formato, generación (gen), último número de diario incluido (s),
 *     marca de la versión antigua incluida (lg), longitudes y suma de comprobación. La copia nueva se escribe en
 *     la ranura que NO es la vigente; la vigente no se toca hasta haber leído y comprobado la nueva.
 *   - Diario de cambios por ranura. Cada entrada: número único (s), generación de la copia a la que se aplica (b),
 *     campos que cambian (c), campos quitados (d), valor final de los hexágonos tocados (x) y, si procede,
 *     «esta entrada precede a la copia gen f» (f) y la marca de la versión antigua (lg). Todo en ASCII (\uXXXX),
 *     así un corte por bytes nunca parte un carácter, y cada línea lleva su suma.
 *   - Antes de cada copia completa, el diario vigente apunta la diferencia exacta (entrada «f»): la copia anterior
 *     más su diario llegan exactamente al estado de la copia nueva.
 *
 * Al abrir:
 *   - Un error al LEER (no se puede abrir un archivo o la base de datos) no es lo mismo que datos dañados:
 *     se bloquea todo guardado y se pide reintentar. Nunca se arranca con progreso incompleto.
 *   - Copia válida más nueva + los diarios que le corresponden, mezclados por número de entrada.
 *   - Si falta la copia más nueva (vacía, desaparecida o dañada): la anterior + su diario + el diario de la
 *     desaparecida. Se avisa, y si no se puede demostrar que está completo, se dice.
 *   - Antes de rehacer una copia dañada se guarda aparte lo que contenía.
 *
 * Migración desde youmap-v1: copia literal, comprobada campo a campo y por recuentos. youmap-v1 y
 * youmap-v1-hex10 no se borran ni se modifican. Si una versión antigua de la app vuelve a escribir en youmap-v1,
 * se detecta (suma distinta de la marca lg) y la app pregunta qué hacer; nunca se ignora en silencio.
 */
(function () {
'use strict';
const FMT = 1;                         // formato del almacén
const LEGACY = 'youmap-v1';            // localStorage de antes (no se borra ni se cambia)
const MARCA = 'youmap-v1-almacen';     // marca pequeña en localStorage: «los datos viven ya en el almacén nuevo»
const DIARIO_MAX_BYTES = 4e6, DIARIO_MAX_ENTRADAS = 400, CELDAS_MAX_DIARIO = 20000;
const CH = 1 << 20;                    // trozos de 1 M caracteres al hablar con el iPhone
const RESCATES_MAX = 5, RESCATES_MAX_BYTES = 100e6;           // límite de copias de rescate que pide la app
const ESPERA_MIN = 60e3, ESPERA_MAX = 15 * 60e3;              // reintentos de la copia completa si falla

/* ---------- Suma de comprobación (cyrb53, dos vueltas de 53 bits) ---------- */
function h53(str, seed) {
  let h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
  for (let i = 0, ch; i < str.length; i++) { ch = str.charCodeAt(i); h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677); }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507); h1 ^= Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507); h2 ^= Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}
const suma = s => h53(s, 0) + '.' + h53(s, 0x9e3779b9) + '.' + s.length;
const clave = h => String(h).replace(/[^a-z0-9]/gi, '-');
const msg = e => String(e && (e.message || e.name) || e);

/* JSON solo con caracteres ASCII: lo no ASCII va como \uXXXX (JSON válido, se lee igual) */
const ascii = s => s.replace(/[\u007f-\uffff]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
const JA = v => ascii(JSON.stringify(v));
const J = v => v === undefined ? undefined : JSON.stringify(v);

/* ---------- Copia completa: el estado se parte en «core» (todo menos hex) y «hex» ---------- */
function partir(o) {
  const core = {}; for (const k of Object.keys(o)) if (k !== 'hex') core[k] = o[k];
  return { core: JA(core), hex: o.hex === undefined ? '' : JA(o.hex) };
}
function unir(core, hex) { const o = JSON.parse(core); if (hex !== '') o.hex = JSON.parse(hex); return o; }
function registro(gen, core, hex, extra) {
  return { hdr: Object.assign({ fmt: FMT, gen, t: Date.now(), n: core.length, m: hex.length, h: suma(core + '\n' + hex) }, extra || {}), core, hex };
}
function valida(rec) {
  if (!rec || !rec.hdr || typeof rec.core !== 'string' || typeof rec.hex !== 'string') return 'incompleta';
  const h = rec.hdr;
  if (typeof h.fmt !== 'number' || typeof h.gen !== 'number') return 'cabecera';
  if (h.fmt > FMT) return 'nueva';
  if (h.n !== rec.core.length || h.m !== rec.hex.length) return 'longitud';
  if (h.h !== suma(rec.core + '\n' + rec.hex)) return 'suma';
  return '';
}

/* ---------- Comparación campo a campo y recuentos (migración, avisos y pruebas) ---------- */
function diferencias(a, b) {
  const out = [];
  for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) if (J(a[k]) !== J(b[k])) out.push(k);
  return out;
}
const n = o => o && typeof o === 'object' ? Object.keys(o).length : 0;
function recuentos(o) {
  const hex = o.hex && typeof o.hex === 'object' ? o.hex : {};
  let visitas = 0; for (const c in hex) visitas += +hex[c] || 0;
  const reclam = o.claimed && typeof o.claimed === 'object' ? Object.values(o.claimed).reduce((s, x) => s + (Array.isArray(x) ? x.length : 0), 0) : 0;
  return {
    campos: Object.keys(o).length, hexagonos: n(hex), visitas, xp: o.xp, km: o.km, paises: n(o.ci), lugares: n(o.mons), medallas: n(o.ach),
    misiones: reclam, diasMisiones: n(o.claimed), cofres: n(o.chests), dias: n(o.days), racha: o.streak, mejorRacha: o.best, amigos: n(o.friends),
    importaciones: n(o.imp), deseos: o.wish ? n(o.wish.c) + n(o.wish.p) + n(o.wish.r) : 0, aMano: o.man ? n(o.man.c) + n(o.man.r) : 0,
    vuelos: o.flights, nombre: o.name, color: o.color, uid: o.uid, perfil: n(o.pf),
    ajustes: [o.ms, o.gm, o.skyk, o.ov, o.cst, o.sky].map(x => x === undefined ? '-' : String(x)).join('|'),
  };
}

/* ---------- Añadir el progreso de una versión antigua sin contar nada dos veces ----------
   base = lo que había en youmap-v1 la última vez que se incorporó (copia de referencia). Con base se suma solo lo
   que la versión antigua añadió desde entonces. Sin base no se puede saber: hexágonos y contadores toman el
   MÁXIMO de los dos lados (nunca la suma), y las listas se unen. */
function mezclarAntiguo(actual, antiguo, base) {
  const o = JSON.parse(JSON.stringify(actual)), a = antiguo || {}, b = base || null;
  const res = { hexNuevos: 0, visitas: 0, xp: 0, km: 0, lugares: 0, paises: 0, medallas: 0, conBase: !!b };
  const num = v => typeof v === 'number' && isFinite(v) ? v : 0;
  const delta = (k, ob, ab, bb) => b ? Math.max(0, num(ab && ab[k]) - num(bb && bb[k])) : Math.max(0, num(ab && ab[k]) - num(ob && ob[k]));
  o.hex = o.hex && typeof o.hex === 'object' ? o.hex : {};
  for (const c in (a.hex || {})) {
    const d = delta(c, o.hex, a.hex, b && b.hex);
    if (d > 0) { if (!o.hex[c]) res.hexNuevos++; o.hex[c] = num(o.hex[c]) + d; res.visitas += d; }
  }
  for (const k of ['xp', 'km', 'flights']) { const d = delta(k, o, a, b); if (d > 0) { o[k] = num(o[k]) + d; if (k !== 'flights') res[k] += d; } }
  const unirFechas = (dst, src, cont) => { if (!src || typeof src !== 'object') return dst; dst = dst && typeof dst === 'object' ? dst : {};
    for (const k in src) { if (!(k in dst)) { dst[k] = src[k]; if (cont) res[cont]++; } else if (typeof dst[k] === 'number' && typeof src[k] === 'number' && src[k] < dst[k]) dst[k] = src[k]; } return dst; };
  o.mons = unirFechas(o.mons, a.mons, 'lugares'); o.ci = unirFechas(o.ci, a.ci, 'paises'); o.ach = unirFechas(o.ach, a.ach, 'medallas');
  o.chests = unirFechas(o.chests, a.chests); o.imp = unirFechas(o.imp, a.imp); o.friends = unirFechas(o.friends, a.friends);
  for (const g of ['man', 'wish']) if (a[g]) { o[g] = o[g] && typeof o[g] === 'object' ? o[g] : {}; for (const k in a[g]) o[g][k] = unirFechas(o[g][k], a[g][k]); }
  if (a.claimed) { o.claimed = o.claimed || {}; for (const d in a.claimed) { const s = new Set([...(o.claimed[d] || []), ...(a.claimed[d] || [])]); o.claimed[d] = [...s]; } }
  if (a.days) { o.days = o.days || {};
    for (const d in a.days) { const od = o.days[d] || {}, ad = a.days[d] || {}, bd = b && b.days ? b.days[d] : null;
      for (const f in ad) { if (typeof ad[f] !== 'number') { if (!(f in od)) od[f] = ad[f]; continue; }
        if (f === 'rv') od[f] = Math.max(num(od[f]), ad[f]); else { const dd = delta(f, od, ad, bd); if (dd > 0) od[f] = num(od[f]) + dd; } }
      o.days[d] = od; } }
  o.best = Math.max(num(o.best), num(a.best));
  if (typeof a.last === 'string' && (!o.last || a.last > o.last)) { o.last = a.last; if (typeof a.streak === 'number') o.streak = a.streak; }
  if (a.pf && typeof a.pf === 'object') { o.pf = o.pf || {}; for (const k in a.pf) if (!(k in o.pf)) o.pf[k] = a.pf[k]; }
  for (const k in a) if (!(k in o)) o[k] = a[k];     // campos que solo tenía la versión antigua
  return { S: o, res };
}

/* =========================================================================================================
 * Motores: misma interfaz para IndexedDB y para los archivos del iPhone. Un error de lectura LANZA (no se
 * confunde con «no existe»); «no existe» devuelve null; algo que existe pero no se entiende devuelve {roto}.
 *   leerCopia(L) · escribirCopia(L, reg) · leerDiario(L) -> [líneas] · anotar(L, s, línea) · vaciarDiario(L)
 *   leerMeta() · escribirMeta(o) · guardarRescate(k, texto) · leerRescate(k) · listarRescates() · borrarRescate(k)
 *   volcado()
 * ========================================================================================================= */
function motorIDB() {
  let db;
  const req = r => new Promise((ok, ko) => { r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); });
  const tx = (stores, modo, fn) => new Promise((ok, ko) => {
    let t; try { t = db.transaction(stores, modo, modo === 'readwrite' ? { durability: 'strict' } : undefined); } catch (e) { try { t = db.transaction(stores, modo); } catch (e2) { ko(e2); return; } }
    let res; try { Promise.resolve(fn(t)).then(v => { res = v; }, e => { try { t.abort(); } catch (x) {} ko(e); }); } catch (e) { try { t.abort(); } catch (x) {} ko(e); return; }
    t.oncomplete = () => ok(res); t.onerror = () => ko(t.error || new Error('idb')); t.onabort = () => ko(t.error || new Error('abortada'));
  });
  return {
    nombre: 'idb',
    async abrir() {
      db = await new Promise((ok, ko) => {
        const r = indexedDB.open('tracemap-almacen', 1);
        r.onupgradeneeded = () => { const d = r.result; for (const s of ['copias', 'diario', 'meta', 'rescate']) if (!d.objectStoreNames.contains(s)) d.createObjectStore(s); };
        r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); r.onblocked = () => ko(new Error('bloqueada'));
      });
    },
    leerCopia: L => tx(['copias'], 'readonly', t => req(t.objectStore('copias').get(L))).then(v => v === undefined ? null : (v && typeof v === 'object' ? v : { roto: String(v) })),
    escribirCopia: (L, reg) => tx(['copias'], 'readwrite', t => { t.objectStore('copias').put(reg, L); }),
    leerDiario: L => tx(['diario'], 'readonly', t => req(t.objectStore('diario').getAll(IDBKeyRange.bound([L, 0], [L, Infinity])))),
    /* add: si ya hubiera una entrada con ese número, falla (nunca sobrescribe una entrada guardada) */
    anotar: (L, s, linea) => tx(['diario'], 'readwrite', t => { t.objectStore('diario').add(linea, [L, s]); }),
    vaciarDiario: L => tx(['diario'], 'readwrite', t => { t.objectStore('diario').delete(IDBKeyRange.bound([L, 0], [L, Infinity])); }),
    leerMeta: () => tx(['meta'], 'readonly', t => req(t.objectStore('meta').get('estado'))).then(v => v || null),
    escribirMeta: o => tx(['meta'], 'readwrite', t => { t.objectStore('meta').put(o, 'estado'); }),
    guardarRescate: (k, txt) => tx(['rescate'], 'readwrite', t => { t.objectStore('rescate').put(txt, k); }),
    leerRescate: k => tx(['rescate'], 'readonly', t => req(t.objectStore('rescate').get(k))).then(v => v === undefined ? null : v),
    listarRescates: () => tx(['rescate'], 'readonly', t => new Promise((ok, ko) => { const out = []; const c = t.objectStore('rescate').openCursor();
      c.onsuccess = () => { const cur = c.result; if (!cur) { ok(out); return; } out.push({ k: String(cur.key), bytes: typeof cur.value === 'string' ? cur.value.length : 0 }); cur.continue(); }; c.onerror = () => ko(c.error); })),
    borrarRescate: k => tx(['rescate'], 'readwrite', t => { t.objectStore('rescate').delete(k); }),
    async volcado() {
      const o = { motor: 'idb', meta: await this.leerMeta(), copias: {}, diario: {} };
      for (const L of 'AB') { o.copias[L] = await this.leerCopia(L); o.diario[L] = await this.leerDiario(L); }
      return JSON.stringify(o);
    },
  };
}

/* Medidas del plugin del iPhone (tiempos de ida y vuelta y de forzar al disco): solo cuentan, no guardan nada */
const MEDIDAS = {};
function medir(P0) {
  const env = typeof window.__tmEnvolverPlugin === 'function' ? window.__tmEnvolverPlugin(P0) : P0;   // solo en la compilación de pruebas
  const P = {};
  for (const op of ['put', 'append', 'get', 'info', 'remove']) {
    P[op] = async function (a) {
      const t0 = performance.now(), r = await env[op](a), dt = performance.now() - t0;
      const M = MEDIDAS[op] || (MEDIDAS[op] = { n: 0, ms: 0, max: 0, disco: { n: 0, ms: 0, max: 0, modo: '' }, tramos: [0, 0, 0, 0, 0, 0] });
      M.n++; M.ms += dt; M.max = Math.max(M.max, dt);
      M.tramos[dt < 5 ? 0 : dt < 20 ? 1 : dt < 50 ? 2 : dt < 200 ? 3 : dt < 1000 ? 4 : 5]++;
      if (r && typeof r.ms === 'number') { M.disco.n++; M.disco.ms += r.ms; M.disco.max = Math.max(M.disco.max, r.ms); M.disco.modo = r.forzado || M.disco.modo; }
      return r;
    };
  }
  return P;
}
function motorNativo(P0) {
  const P = medir(P0);
  /* Archivos (Application Support/TraceMap): copia-A.tm, copia-B.tm, diario-A.tm, diario-B.tm, estado.tm,
     rescate-*.tm, base-*.tm. El plugin escribe en un .tmp, fuerza la escritura al disco y lo sustituye de golpe;
     el diario se añade al final y se fuerza al disco. Lee con decodificación tolerante: un byte roto no
     inutiliza el archivo, solo la línea que lo contiene (su suma no cuadra). */
  const corte = (s, i) => { const c = s.charCodeAt(i - 1); return c >= 0xd800 && c < 0xdc00 ? i - 1 : i; };
  async function escribir(nombre, txt) {
    if (txt.length <= CH) { await P.put({ name: nombre, data: txt, mode: 'all' }); return; }
    let i = 0, first = true;
    while (i < txt.length) {
      let j = Math.min(txt.length, i + CH); if (j < txt.length) j = corte(txt, j);
      await P.put({ name: nombre, data: txt.slice(i, j), mode: first ? 'begin' : (j >= txt.length ? 'commit' : 'more') }); first = false; i = j;
    }
  }
  async function leer(nombre) {
    let off = 0, partes = [], r;
    do { r = await P.get({ name: nombre, offset: off }); if (!r || !r.exists) return null; partes.push(r.data || ''); off = r.next; } while (typeof off === 'number' && off >= 0);
    return partes.join('');
  }
  const copiaTxt = reg => JSON.stringify(reg.hdr) + '\n' + reg.core + '\n' + reg.hex;
  function copiaDe(txt) {
    const a = txt.indexOf('\n'), b = a < 0 ? -1 : txt.indexOf('\n', a + 1);
    if (a < 0 || b < 0) return { roto: txt };
    try { return { hdr: JSON.parse(txt.slice(0, a)), core: txt.slice(a + 1, b), hex: txt.slice(b + 1) }; } catch (e) { return { roto: txt }; }
  }
  return {
    nombre: 'nativo',
    async abrir() { const r = await P.info(); if (!r || !r.dir) throw new Error('sin carpeta'); },
    /* null = el archivo no existe; '' = existe pero está vacío (posible fallo: se trata como copia dañada) */
    async leerCopia(L) { const t = await leer('copia-' + L + '.tm'); if (t === null) return null; if (t === '') return { roto: '', vacia: true }; return copiaDe(t); },
    escribirCopia: (L, reg) => escribir('copia-' + L + '.tm', copiaTxt(reg)),
    async leerDiario(L) { const t = await leer('diario-' + L + '.tm'); if (t === null) { const a = []; a.falta = true; return a; } return t.split('\n').filter(x => x); },
    /* cada línea empieza en una línea nueva: si una escritura anterior quedó cortada, no estropea la siguiente */
    anotar: (L, s, linea) => P.append({ name: 'diario-' + L + '.tm', data: '\n' + linea + '\n' }),
    /* crea el diario si no existe, sin tocar lo que tenga (así «el diario no está» siempre significa que algo falta) */
    asegurarDiario: L => P.append({ name: 'diario-' + L + '.tm', data: '' }),
    vaciarDiario: L => escribir('diario-' + L + '.tm', ''),
    async leerMeta() { const t = await leer('estado.tm'); if (!t) return null; try { return JSON.parse(t); } catch (e) { return { roto: t }; } },
    escribirMeta: o => escribir('estado.tm', JA(o)),
    guardarRescate: (k, txt) => escribir(k + '.tm', txt),
    leerRescate: k => leer(k + '.tm'),
    async listarRescates() { const r = await P.info(); return ((r && r.files) || []).filter(f => /^(rescate|base)-.*\.tm$/.test(f.name)).map(f => ({ k: f.name.slice(0, -3), bytes: f.size })); },
    borrarRescate: k => P.remove({ name: k + '.tm' }),
    async volcado() {
      const o = { motor: 'nativo', meta: await leer('estado.tm'), copias: {}, diario: {} };
      for (const L of 'AB') { o.copias[L] = await leer('copia-' + L + '.tm'); o.diario[L] = await leer('diario-' + L + '.tm'); }
      return JSON.stringify(o);
    },
  };
}

/* ---------- Lectura de youmap-v1 (igual que en la etapa 1) ---------- */
function leerAntiguo() {
  let raw;
  try { raw = localStorage.getItem(LEGACY); } catch (e) { return { lock: 'read', err: e && e.name || '' }; }
  if (raw === null) return { fresh: true };
  let o = null; try { o = JSON.parse(raw); } catch (e) {}
  if (o && typeof o === 'object' && !Array.isArray(o) && (o.hex === undefined || (o.hex && typeof o.hex === 'object' && !Array.isArray(o.hex)))) return { S: o, raw };
  return { lock: 'bad', raw };
}
function marca() { try { return JSON.parse(localStorage.getItem(MARCA) || 'null'); } catch (e) { return null; } }

/* =========================================================================================================
 * Estado del motor
 * ========================================================================================================= */
const A = {
  FMT, modo: 'antiguo', motor: '', motivo: '', info: {}, soloLectura: false, copiaPendiente: null,
  _m: null, _cur: '', _gen: 0, _genMax: 0, _seq: 0, _jb: 0, _jn: 0, _core: new Map(), _S: null, _hex: null,
  _fresh: false, _forzar: false, _meta: false, _metaActual: null, _lg: undefined, _lgNuevo: undefined,
  _rescatar: null, _proximaCopia: 0, _espera: ESPERA_MIN, _gancho: null,
  _cola: Promise.resolve(), _pend: null, _ult: null, _dirty: null,
  suma, partir, unir, diferencias, recuentos, mezclarAntiguo, ascii,
};
/* Puntos exactos donde las pruebas pueden «cortar» una operación (sin efecto si no hay gancho) */
async function gancho(nombre) { if (A._gancho) await A._gancho(nombre); }

function esNoImplementado(e) { const t = msg(e) + ' ' + (e && e.code || ''); return /UNIMPLEMENTED|not implemented|is not a function|no está implementad/i.test(t); }

async function elegirMotor() {
  const C = window.Capacitor;
  if (C && C.isNativePlatform && C.isNativePlatform()) {
    const P = (C.Plugins && C.Plugins.TraceStore) || (C.registerPlugin && C.registerPlugin('TraceStore'));
    if (P && typeof P.info === 'function') {
      const m = motorNativo(P);
      try { await m.abrir(); return { m }; }
      catch (e) {
        A.info.nativoNo = msg(e);
        /* el plugin existe pero no responde: NO se cambia a IndexedDB (estaría vacío y se acabaría usando youmap-v1) */
        if (!esNoImplementado(e)) return { lectura: true, err: A.info.nativoNo };
      }
    } else A.info.nativoNo = 'sin plugin TraceStore';
  }
  if (window.indexedDB) {
    const m = motorIDB();
    try { await m.abrir(); return { m }; }
    catch (e) {
      A.info.idbNo = msg(e);
      /* si la base de datos existe (o la marca dice que se usaba) y no abre, es un error de lectura, no «no hay nada» */
      let existe = null;
      try { if (indexedDB.databases) existe = (await indexedDB.databases()).some(d => d && d.name === 'tracemap-almacen'); } catch (x) {}
      const mk = marca();
      if (existe === true || (mk && mk.activo)) return { lectura: true, err: A.info.idbNo };
    }
  }
  return null;
}

/* Un solo escritor en la web: si la app está abierta en otra pestaña, esta no guarda (no se pisan entre ellas) */
function pedirCerrojo() {
  if (!navigator.locks || !navigator.locks.request) return Promise.resolve(true);
  return new Promise(res => {
    let intentos = 0;
    const intento = () => navigator.locks.request('trace-map-escritor', { ifAvailable: true }, l => {
      if (!l) { if (++intentos < 12) setTimeout(intento, 250); else res(false); return; }
      res(true); return new Promise(() => {});   // se queda con el cerrojo mientras la pestaña viva
    }).catch(() => res(true));
    intento();
  });
}

/* ---------- Lectura del diario: entradas válidas (suma correcta) y recuento de las dañadas ---------- */
function entradasDe(lineas) {
  const out = [], malasPos = [];
  lineas.forEach((ln, i) => {
    const p = ln.indexOf(' ');
    if (p < 0) { malasPos.push(i); return; }
    const h = ln.slice(0, p), js = ln.slice(p + 1);
    if (suma(js) !== h) { malasPos.push(i); return; }
    try { const e = JSON.parse(js); e._len = ln.length; out.push(e); } catch (x) { malasPos.push(i); }
  });
  /* una línea mala al final es lo normal tras un corte (esa entrada nunca se dio por guardada); en medio, no */
  const malasEnMedio = malasPos.filter(i => i !== lineas.length - 1).length;
  return { ents: out, malas: malasPos.length, malasEnMedio };
}
function aplicar(o, lista, desde) {
  let seq = desde, ok = 0, lg;
  /* orden estable: con el mismo número (un reintento tras una escritura que sí llegó a hacerse), se aplican las dos en el
     orden del archivo y gana la última, que lleva todo lo de la primera y más (N2) */
  lista.sort((a, b) => a.s - b.s);
  for (const e of lista) {
    if (e.s <= desde) continue;
    for (const k in (e.c || {})) o[k] = JSON.parse(e.c[k]);
    for (const k of (e.d || [])) delete o[k];
    if (e.x) { if (!o.hex || typeof o.hex !== 'object') o.hex = {}; for (const c in e.x) { if (e.x[c] === null) delete o.hex[c]; else o.hex[c] = e.x[c]; } }
    if (e.lg !== undefined) lg = e.lg;
    seq = Math.max(seq, e.s); ok++;
  }
  return { seq, ok, lg };
}
function cabeceraDe(raw) {
  if (raw && typeof raw === 'object') return raw.hdr || null;
  if (typeof raw !== 'string' || !raw) return null;
  try { return JSON.parse(raw.slice(0, raw.indexOf('\n'))); } catch (e) { return null; }
}

/* Lee las dos copias y los dos diarios y decide qué estado es el bueno.
   {lectura} error de lectura · {nueva} formato más nuevo · {vacio} nada · {danado} nada recuperable ·
   {S, cur, gen, hdr, seq, genMax, lg, respaldo, integridad, diario, jn, jb, rescatar} */
async function leerAlmacen(m, meta) {
  const cop = {}, dia = {}, lectura = [];
  for (const L of 'AB') {
    let r;
    try { r = await m.leerCopia(L); } catch (e) { lectura.push('copia ' + L + ': ' + msg(e)); continue; }
    if (r === null) cop[L] = { L, estado: 'no' };
    else if (r.roto !== undefined) cop[L] = { L, estado: r.vacia ? 'vacia' : 'rota', raw: r.roto, hdr: cabeceraDe(r.roto) };
    else { const v = valida(r); cop[L] = { L, r, estado: v === '' ? 'ok' : v === 'nueva' ? 'nueva' : 'rota', hdr: r.hdr && typeof r.hdr === 'object' ? r.hdr : null, raw: v === '' ? null : r }; }
  }
  for (const L of 'AB') { try { const ls = await m.leerDiario(L); dia[L] = entradasDe(ls); dia[L].falta = !!ls.falta; } catch (e) { lectura.push('diario ' + L + ': ' + msg(e)); } }
  if (lectura.length) return { lectura: true, detalle: lectura };
  if (cop.A.estado === 'nueva' || cop.B.estado === 'nueva') return { nueva: true };
  /* la generación y el número de entrada más altos que se han visto en cualquier sitio: nunca se repiten */
  let genMax = meta && typeof meta.gen === 'number' ? meta.gen : 0, seqMax = 0;
  for (const L of 'AB') {
    const h = cop[L].hdr; if (h && typeof h.gen === 'number') genMax = Math.max(genMax, h.gen); if (h && typeof h.s === 'number') seqMax = Math.max(seqMax, h.s);
    /* (la «f» de una entrada no cuenta: puede ser un intento de copia que falló y nunca llegó a escribirse) */
    for (const e of dia[L].ents) { if (typeof e.s === 'number') seqMax = Math.max(seqMax, e.s); if (typeof e.b === 'number') genMax = Math.max(genMax, e.b); }
  }
  const buenas = ['A', 'B'].filter(L => cop[L].estado === 'ok').sort((a, b) => cop[b].r.hdr.gen - cop[a].r.hdr.gen);
  const hayAlgo = ['A', 'B'].some(L => cop[L].estado !== 'no') || dia.A.ents.length || dia.B.ents.length;
  if (!buenas.length) return hayAlgo ? { danado: true, genMax, seqMax } : { vacio: true };
  const X = cop[buenas[0]], otra = cop[X.L === 'A' ? 'B' : 'A'], g = X.r.hdr.gen;
  const conNumero = typeof X.r.hdr.s === 'number', base = conNumero ? X.r.hdr.s : 0;
  const o = unir(X.r.core, X.r.hex);
  /* Qué entradas se aplican sobre la copia elegida:
     - Copias con número (desde estas correcciones): TODAS las entradas válidas de los dos diarios posteriores a la copia
       (s > hdr.s), en orden de número. Los números son únicos y crecientes, y cada entrada guarda valores finales, así que
       eso reconstruye exactamente lo último guardado, venga de la ranura que venga.
     - Copias de la etapa 2 (sin número): su diario (b = g) y, si existió una copia más nueva que ya no se puede usar,
       el diario de esa (b = g + 1). */
  const deLaOtra = conNumero ? dia[otra.L].ents.filter(e => e.s > base) : dia[otra.L].ents.filter(e => e.b === g + 1);
  const enlace = dia[X.L].ents.some(e => e.b === g && e.f === g + 1);
  /* ¿Existió una copia más nueva que ya no se puede usar? Sí si hay entradas posteriores en su diario, si se sabe que se
     llegó a escribir una generación mayor, o si en su ranura queda algo (vacío o ilegible) y este diario muestra que se
     empezó a hacer. */
  const sucesoraPerdida = otra.estado !== 'ok' && (deLaOtra.length > 0 || genMax >= g + 1 || (otra.hdr && typeof otra.hdr.gen === 'number' && otra.hdr.gen > g) ||
    ((otra.estado === 'vacia' || (otra.estado === 'rota' && !otra.hdr)) && enlace));
  const propias = conNumero ? dia[X.L].ents.filter(e => e.s > base) : dia[X.L].ents.filter(e => e.b === g);
  const usarOtra = conNumero || sucesoraPerdida;
  const ap = aplicar(o, propias.concat(usarOtra ? deLaOtra : []), base);
  const lg = ap.lg !== undefined ? ap.lg : X.r.hdr.lg;
  /* ¿Se puede demostrar que no falta nada? */
  let integridad = 'ok';
  /* líneas dañadas en medio de un diario = entradas perdidas. En el diario de la otra ranura solo cuentan si ese diario
     tiene entradas posteriores a la copia (si no, son entradas viejas ya incluidas en la copia) */
  const malasEnMedio = dia[X.L].malasEnMedio + (usarOtra && deLaOtra.length ? dia[otra.L].malasEnMedio : 0);
  /* «recuperada» solo si queda el rastro completo: el enlace de este diario a la copia perdida y el diario de esa copia
     con entradas (si su diario tampoco está, no se puede saber qué se apuntó después: N5) */
  if (sucesoraPerdida) integridad = (enlace && genMax <= g + 1 && deLaOtra.length > 0) ? 'recuperada' : 'dudosa';
  /* Copias de la etapa 2 (sin número): una línea dañada en medio es una entrada perdida. Con número, lo que decide son los
     huecos (abajo): una línea cortada que después se volvió a escribir con el mismo número no es una pérdida (N4) */
  if (!conNumero && malasEnMedio) integridad = 'dudosa';
  /* el diario de la copia vigente ha desaparecido (en el iPhone se distingue de «vacío»): no se puede saber qué tenía (N6) */
  if (dia[X.L].falta) integridad = 'dudosa';
  const rescatar = (otra.estado === 'rota') ? { L: otra.L, raw: otra.raw } : null;
  const aplicadas = propias.concat(usarOtra ? deLaOtra : []);
  /* Los números de entrada no se saltan nunca (un intento fallido no gasta número): si falta alguno entre la copia y la
     última entrada, se ha perdido una entrada entera (por ejemplo, una línea borrada o un diario cortado por dentro) */
  let huecos = 0;
  if (conNumero) { let esp = base + 1; for (const n of [...new Set(aplicadas.map(e => e.s))].sort((a, b) => a - b)) { if (n !== esp) huecos += n - esp; esp = n + 1; } }
  if (huecos) integridad = 'dudosa';
  const jb = aplicadas.reduce((t, e) => t + e._len, 0), jn = aplicadas.length;
  return {
    S: o, cur: X.L, gen: g, hdr: X.r.hdr, seq: Math.max(seqMax, ap.seq), genMax: Math.max(genMax, g), lg,
    respaldo: sucesoraPerdida, integridad, otra: otra.estado, rescatar,
    diario: { aplicadas: ap.ok, malas: dia.A.malas + dia.B.malas, malasEnMedio, huecos }, jn, jb,
  };
}

function mapaCore(S) { const mp = new Map(); for (const k of Object.keys(S)) if (k !== 'hex') { const j = J(S[k]); if (j !== undefined) mp.set(k, j); } return mp; }
function adoptar(r, S) {
  A._cur = r.cur; A._gen = r.gen; A._genMax = Math.max(r.genMax || 0, r.gen); A._seq = r.seq;
  A._jb = r.jb || 0; A._jn = r.jn || 0; A._S = S; A._hex = S.hex; A._core = mapaCore(S);
}

/* ---------- Copias de referencia (base) y de rescate ---------- */
async function guardarBase(m, raw, lg) {
  const k = 'base-' + clave(lg);
  try { if ((await m.leerRescate(k)) === raw) return true; await m.guardarRescate(k, raw); return (await m.leerRescate(k)) === raw; } catch (e) { return false; }
}
async function leerBase(m, lg) { if (lg === undefined) return null; try { return await m.leerRescate('base-' + clave(lg)); } catch (e) { return null; } }
async function guardarRescateEn(m, txt, interno) {
  if (!interno) {
    const lista = (await m.listarRescates()).filter(r => r.k.startsWith('rescate-'));
    const bytes = lista.reduce((s, r) => s + (r.bytes || 0), 0);
    if (lista.length >= RESCATES_MAX || bytes + txt.length > RESCATES_MAX_BYTES) { A.motivo = 'limite'; return ''; }
  }
  const k = 'rescate-' + Date.now() + (interno ? '-auto' : '');
  await m.guardarRescate(k, txt);
  return (await m.leerRescate(k)) === txt ? k : '';
}

/* ---------- Migración desde youmap-v1 ---------- */
async function migrar(m, ant) {
  const obj = ant.S, lg = suma(ant.raw);
  const p = partir(obj), reg = registro(1, p.core, p.hex, { mig: 1, s: 0, lg });
  await m.escribirCopia('A', reg);
  await gancho('mig-tras-copia');
  const back = await m.leerCopia('A');
  if (valida(back)) throw new Error('la copia migrada no se ha podido comprobar (' + valida(back) + ')');
  const leido = unir(back.core, back.hex);
  const dif = diferencias(obj, leido);
  if (dif.length) throw new Error('campos distintos tras copiar: ' + dif.join(', '));
  const antes = recuentos(obj), despues = recuentos(leido);
  if (J(antes) !== J(despues)) throw new Error('recuentos distintos tras copiar');
  const deTexto = JSON.parse(ant.raw), dif2 = diferencias(deTexto, leido);
  if (dif2.length) throw new Error('distinto del texto original: ' + dif2.join(', '));
  /* copia de referencia de youmap-v1: si una versión antigua sigue escribiendo, permite sumar solo lo nuevo */
  await guardarBase(m, ant.raw, lg);
  await gancho('mig-tras-base');
  await m.vaciarDiario('A'); await m.vaciarDiario('B');
  await gancho('mig-tras-vaciar');
  const meta = { activo: true, fmt: FMT, desde: LEGACY, t: Date.now(), largoOriginal: ant.raw.length, sumaOriginal: lg, recuentos: antes, gen: 1, lg };
  await m.escribirMeta(meta);
  const mb = await m.leerMeta();
  if (!mb || !mb.activo || mb.sumaOriginal !== meta.sumaOriginal) throw new Error('no se ha podido comprobar la marca de migración');
  await gancho('mig-tras-meta');
  try { localStorage.setItem(MARCA, JSON.stringify({ activo: true, motor: m.nombre, t: meta.t })); } catch (e) {}
  A._metaActual = meta;
  return { S: leido, recuentos: antes, lg };
}

/* =========================================================================================================
 * Arranque: devuelve qué datos usar y en qué modo. Nunca lanza.
 *   {modo, S?, raw?, lock?, fresh?, migrado?, recuperado?, integridad?, antiguo?, err?}
 *   lock: 'lectura' (no se puede leer ahora: reintentar) · 'almacen' (dañado sin copia válida) · 'nueva' ·
 *         'pestana' · y los de la etapa 1 en modo antiguo ('read', 'bad')
 * ========================================================================================================= */
A.abrir = async function () {
  try { return await abrir(); } catch (e) {
    A.info.error = msg(e);
    /* si algo inesperado falla con el almacén ya en uso, no se vuelve a youmap-v1: se bloquea */
    if (A._m || (marca() || {}).activo) { A.modo = A._m ? 'nuevo' : 'antiguo'; return { modo: A.modo, lock: 'lectura', err: A.info.error }; }
    const ant = leerAntiguo(); A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo', err: A.info.error }, ant);
  }
};
async function volcadoSeguro(m) { try { return await m.volcado(); } catch (e) { return null; } }
async function abrir() {
  const mk = marca();
  const el = await elegirMotor();
  if (el && el.lectura) { A.modo = 'antiguo'; return { modo: 'antiguo', lock: 'lectura', raw: null, err: el.err }; }
  if (!el) {
    A.modo = 'antiguo';
    if (mk && mk.activo) return { modo: 'antiguo', lock: 'almacen', raw: null, err: A.info.nativoNo || A.info.idbNo || 'sin almacén' };
    return Object.assign({ modo: 'antiguo' }, leerAntiguo());
  }
  const m = el.m; A._m = m; A.motor = m.nombre;
  if (m.nombre === 'idb') {
    if (!(await pedirCerrojo())) A.soloLectura = true;
    /* web: pedir que el navegador no borre estos datos por falta de uso (Firefox lo pregunta en pantalla: ahí no) */
    try { if (navigator.storage && navigator.storage.persist && !/Firefox\//.test(navigator.userAgent) && !(await navigator.storage.persisted())) A.info.persistente = await navigator.storage.persist(); } catch (e) {}
  }
  let meta;
  try { meta = await m.leerMeta(); } catch (e) { A.modo = 'nuevo'; return { modo: 'nuevo', lock: 'lectura', raw: null, err: 'estado: ' + msg(e) }; }
  if (meta && meta.roto !== undefined) { meta = null; A._meta = true; }   // estado ilegible: se reescribe en el próximo guardado
  if (meta && meta.fmt > FMT) { A.modo = 'nuevo'; return { modo: 'nuevo', lock: 'nueva' }; }
  A._metaActual = meta;
  const r = await leerAlmacen(m, meta);
  if (r.lectura) { A.modo = 'nuevo'; A.info.lectura = r.detalle; return { modo: 'nuevo', lock: 'lectura', raw: await volcadoSeguro(m), err: r.detalle.join(' · ') }; }
  if (r.nueva) { A.modo = 'nuevo'; return { modo: 'nuevo', lock: 'nueva' }; }
  /* ¿El almacén ya era el bueno? Sí si lo dice su estado o la marca, si hay algo dañado, o si tiene algo más que la
     primera copia de una migración sin terminar. Solo en ese último caso (o si está vacío) se vuelve a youmap-v1. */
  const migracionAMedias = r.S && r.gen === 1 && r.hdr && r.hdr.mig === 1 && r.seq === 0 && !(meta && meta.activo);
  const activo = (meta && meta.activo) || (mk && mk.activo) || r.danado || (r.S && !migracionAMedias);
  if (activo) {
    A.modo = 'nuevo';
    if (!r.S) {
      /* nada legible: cuando el usuario elija cómo recuperar, la copia nueva debe ir por delante de TODO lo que hay escrito
         (generación y número de entrada mayores), para que al volver a abrir no se mezclen entradas viejas encima (N1) */
      A._genMax = Math.max(A._genMax || 0, r.genMax || 0, (meta && meta.gen) || 0); A._seq = Math.max(A._seq || 0, r.seqMax || 0);
      A._lg = meta && meta.lg !== undefined ? meta.lg : (meta && meta.sumaOriginal); A._lgNuevo = A._lg;
      A.info.danado = true; return { modo: 'nuevo', lock: 'almacen', raw: await volcadoSeguro(m), meta };
    }
    adoptar(r, r.S);
    if (!(meta && meta.activo)) A._meta = true;
    A._lg = r.lg !== undefined ? r.lg : (meta && meta.lg !== undefined ? meta.lg : (meta && meta.sumaOriginal)); A._lgNuevo = A._lg;
    if (r.respaldo || r.rescatar) { A._forzar = true; A._rescatar = r.rescatar; }   // rehacer la copia que falta (nunca la buena)
    /* si no se puede demostrar que esté completo: se guarda aparte todo tal cual está y la próxima copia completa deja un
       punto de partida limpio, para que el aviso no se repita en cada arranque */
    if (r.integridad === 'dudosa' && !A.soloLectura) {
      /* una sola copia aparte por cada estado distinto (si la copia completa no se puede hacer, no se repite en cada arranque) */
      /* la marca es la copia de partida (generación y suma): mientras no haya otra copia completa, no se repite */
      try { const h = r.gen + ':' + (r.hdr && r.hdr.h); let ya = null; try { ya = localStorage.getItem(MARCA + '-dudosa'); } catch (e) {}
        const v = ya !== h ? await volcadoSeguro(m) : null;
        if (v) { A.info.rescateDudosa = await guardarRescateEn(m, v, true); if (A.info.rescateDudosa) try { localStorage.setItem(MARCA + '-dudosa', h); } catch (e) {} } } catch (e) {}
      A._forzar = true;
    }
    const out = { modo: 'nuevo', S: r.S, diario: r.diario, integridad: r.integridad };
    if (r.respaldo || r.integridad === 'dudosa') out.recuperado = { respaldo: r.respaldo, otra: r.otra, integridad: r.integridad, diario: r.diario };
    out.antiguo = await revisarAntiguo();
    if (A.soloLectura) out.lock = 'pestana';
    return out;
  }
  /* Almacén sin activar: se lee youmap-v1 como en la etapa 1 y, si se puede, se migra */
  const ant = leerAntiguo();
  if (ant.lock) { A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo' }, ant); }
  if (A.soloLectura) { A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo', lock: 'pestana' }, ant); }
  if (ant.fresh) { A.modo = 'nuevo'; A._fresh = true; return { modo: 'nuevo', fresh: true }; }
  try {
    const rm = await migrar(m, ant);
    adoptar({ cur: 'A', gen: 1, genMax: 1, seq: 0 }, rm.S);
    A._lg = rm.lg; A._lgNuevo = rm.lg;
    A.modo = 'nuevo';
    return { modo: 'nuevo', S: rm.S, migrado: rm.recuentos };
  } catch (e) {
    A.modo = 'antiguo'; A.info.migracion = msg(e);
    return Object.assign({ modo: 'antiguo', migErr: A.info.migracion }, ant);
  }
}

/* ---------- Versión antigua de la app: ¿ha cambiado youmap-v1 desde lo último incorporado? ---------- */
async function revisarAntiguo() {
  let raw = null; try { raw = localStorage.getItem(LEGACY); } catch (e) { return null; }
  if (raw === null) return null;
  const h = suma(raw);
  /* lo ya decidido aunque aún no se haya podido guardar (marca pendiente) también cuenta como incorporado (P5) */
  const ref = A._lgNuevo !== undefined ? A._lgNuevo : A._lg;
  if (h === A._lg || h === ref) return null;
  let S = null; try { const o = JSON.parse(raw); if (o && typeof o === 'object' && !Array.isArray(o)) S = o; } catch (e) {}
  const baseTxt = (ref !== A._lg && A._baseNuevo && suma(A._baseNuevo) === ref) ? A._baseNuevo : await leerBase(A._m, ref);
  let base = null; try { base = baseTxt ? JSON.parse(baseTxt) : null; } catch (e) {}
  return { raw, hash: h, S, base, recuentos: S ? recuentos(S) : null };
}
A.revisarAntiguo = () => A._m && A.modo === 'nuevo' ? revisarAntiguo() : Promise.resolve(null);
/* El usuario ya ha decidido qué hacer con esa versión de youmap-v1: la marca viaja con el siguiente guardado */
A.marcarAntiguo = function (hash, raw) { A._lgNuevo = hash; A._baseNuevo = typeof raw === 'string' ? raw : null; };
A.guardarBase = function (raw) { return A._m ? guardarBase(A._m, raw, suma(raw)) : Promise.resolve(false); };

/* ---------- Guardar ---------- */
/* Devuelve una promesa que se resuelve a true solo cuando lo guardado se ha escrito y comprobado */
A.guardar = function (S, dirty) {
  A._ult = S; A._dirty = dirty || A._dirty;
  if (A._pend) return A._pend;
  const p = A._cola.then(() => { A._pend = null; return guardarYa(); });
  A._pend = p; A._cola = p.catch(() => {});
  return p;
};

async function guardarYa() {
  const S = A._ult, m = A._m;
  A.motivo = '';
  if (!m) { A.motivo = 'sin almacén'; return false; }
  if (A.soloLectura) { A.motivo = 'pestana'; return false; }
  /* Los hexágonos apuntados se toman y se vacía la lista en el mismo instante: lo que cambie mientras se escribe
     queda para el siguiente guardado. Si la escritura falla, se vuelven a apuntar. */
  const dirtySet = A._dirty || new Set(), tomadas = [...dirtySet]; dirtySet.clear();
  try {
    if (A._fresh) {
      let ya = null; try { ya = localStorage.getItem(LEGACY); } catch (e) { ya = '?'; }
      if (ya !== null) { A.motivo = 'found'; for (const c of tomadas) dirtySet.add(c); return false; }
    }
    const nuevo = A._fresh || !A._cur || A._meta;
    const toca = nuevo || A._forzar || S !== A._S || S.hex !== A._hex || tomadas.length > CELDAS_MAX_DIARIO || A._jb > DIARIO_MAX_BYTES || A._jn > DIARIO_MAX_ENTRADAS;
    /* si la copia completa viene fallando, se espera antes de volver a intentarla; mientras, todo va al diario */
    if (toca && (!A._cur || A._fresh || Date.now() >= A._proximaCopia)) return await copia(S, tomadas, nuevo);
    return await anotarCambios(S, tomadas);
  } catch (e) {
    for (const c of tomadas) dirtySet.add(c);
    /* IndexedDB: ese número de entrada ya existe (un intento anterior sí se escribió aunque diera error): se pasa al
       siguiente; lo que llevaba esa entrada vuelve a ir en la próxima, que se calcula desde lo último confirmado */
    if (e && e.name === 'ConstraintError') A._seq++;
    A.motivo = (e && (e.name === 'QuotaExceededError' || /quota|space|espacio/i.test(e.message || ''))) ? 'QuotaExceededError' : (e && e.name) || 'error';
    A.info.ultimoError = msg(e);
    return false;
  }
}

/* Cambios desde lo último guardado, calculados en este mismo instante (sin esperas) */
function cambios(S, tomadas) {
  const c = {}, d = [], x = {}, coreAhora = new Map(); let hay = false;
  for (const k of Object.keys(S)) {
    if (k === 'hex') continue;
    const j = J(S[k]);
    if (j === undefined) continue;
    coreAhora.set(k, j);
    if (A._core.get(k) !== j) { c[k] = j; hay = true; }
  }
  for (const k of A._core.keys()) if (!coreAhora.has(k)) { d.push(k); hay = true; }
  const set = new Set(tomadas);
  if (S.hex !== A._hex) { const nu = S.hex || {}, vi = A._hex || {}; for (const cc in nu) if (nu[cc] !== vi[cc]) set.add(cc); for (const cc in vi) if (!(cc in nu)) set.add(cc); }
  for (const cc of set) { const v = S.hex ? S.hex[cc] : undefined; x[cc] = v === undefined ? null : v; hay = true; }
  if (A._lgNuevo !== A._lg) hay = true;
  return { hay, c, d, x, n: set.size, coreAhora };
}
function entrada(ch, extra) {
  const e = Object.assign({ s: A._seq + 1, b: A._gen }, extra || {});
  if (Object.keys(ch.c).length) e.c = ch.c; if (ch.d.length) e.d = ch.d; if (ch.n) e.x = ch.x; if (A._lgNuevo !== A._lg && A._lgNuevo !== undefined) e.lg = A._lgNuevo;
  const js = JA(e); return { e, linea: suma(js) + ' ' + js };
}
async function anotarCambios(S, tomadas) {
  const ch = cambios(S, tomadas);
  if (!ch.hay) return true;
  const { e, linea } = entrada(ch), lg = A._lgNuevo;
  await gancho('antes-diario');
  await A._m.anotar(A._cur, e.s, linea);
  A._seq = e.s; A._jb += linea.length; A._jn++;
  A._core = ch.coreAhora; A._S = S; A._hex = S.hex; A._lg = lg;   // lo escrito es justo lo calculado arriba
  await gancho('tras-diario');
  return true;
}

/* Copia completa en la ranura que no es la vigente; la vigente no se toca hasta comprobar la nueva */
async function copia(S, tomadas, nuevo) {
  const m = A._m;
  /* todo se calcula en el mismo instante: la entrada «f» del diario vigente y la copia nueva describen el mismo estado */
  const ch = A._cur ? cambios(S, tomadas) : null;
  const p = partir(S), hexAhora = S.hex, coreAhora = mapaCore(S), lg = A._lgNuevo;
  const destino = A._cur === 'A' ? 'B' : 'A', gen = Math.max(A._gen, A._genMax) + 1;
  let enDiario = false, sCopia = A._seq;
  if (ch) {
    const { e, linea } = entrada(ch, { f: gen });   // siempre: enlaza la copia nueva con este diario
    await gancho('antes-diario');
    await m.anotar(A._cur, e.s, linea);
    A._seq = e.s; sCopia = e.s; A._jb += linea.length; A._jn++; A._core = ch.coreAhora; A._S = S; A._hex = hexAhora; A._lg = lg; enDiario = true;
    await gancho('tras-diario');
  }
  /* el diario de la ranura de destino debe existir ANTES de escribir la copia (sin vaciarlo todavía): si la app muere justo
     después de la copia, al abrir no parecerá que falta (P1 de la segunda revisión) */
  if (m.asegurarDiario) { try { await m.asegurarDiario(destino); } catch (e) {} }
  const extra = { s: sCopia }; if (lg !== undefined) extra.lg = lg;
  const reg = registro(gen, p.core, p.hex, extra);
  try {
    if (A._rescatar && A._rescatar.L === destino) {
      /* antes de rehacer una copia dañada, se guarda aparte lo que contenía */
      const txt = typeof A._rescatar.raw === 'string' ? A._rescatar.raw : JSON.stringify(A._rescatar.raw);
      const k = await guardarRescateEn(m, txt, true);
      if (!k) throw new Error('no se ha podido guardar aparte la copia dañada antes de rehacerla');
      A._rescatar = null; A.info.rescateAuto = k;
    }
    await m.escribirCopia(destino, reg);
    await gancho('tras-copia');
    const back = await m.leerCopia(destino);
    const err = valida(back);
    if (err || back.hdr.gen !== gen || back.hdr.h !== reg.hdr.h) throw new Error('la copia nueva no ha pasado la comprobación (' + (err || 'distinta') + ')');
    await gancho('tras-comprobar');
  } catch (e) {
    /* Si los cambios ya están en el diario, están guardados: solo falta la copia completa. Se reintentará más tarde,
       cada vez más espaciado, y se avisa. La copia vigente y su diario siguen intactos. */
    if (enDiario) {
      A._forzar = true; A._proximaCopia = Date.now() + A._espera; A._espera = Math.min(A._espera * 2, ESPERA_MAX);
      const q = e && (e.name === 'QuotaExceededError' || /quota|space|espacio/i.test(e.message || ''));
      A.copiaPendiente = { desde: (A.copiaPendiente && A.copiaPendiente.desde) || Date.now(), fallos: ((A.copiaPendiente && A.copiaPendiente.fallos) || 0) + 1, espacio: !!q, error: msg(e) };
      A.info.copiaPendiente = msg(e);
      return true;
    }
    throw e;
  }
  /* comprobada: ahora sí es la vigente. El diario viejo de esa ranura ya no sirve (es de otra generación) */
  try { await m.vaciarDiario(destino); } catch (e) {}
  await gancho('tras-vaciar');
  const meta = Object.assign({}, A._metaActual || {}, { activo: true, fmt: FMT, gen, t: Date.now() });
  if (lg !== undefined) meta.lg = lg;
  if (!A._metaActual) meta.desde = A._fresh ? null : 'almacen';
  if (nuevo) {
    await m.escribirMeta(meta);
    const mb = await m.leerMeta(); if (!mb || !mb.activo) throw new Error('no se ha podido comprobar la marca');
    try { localStorage.setItem(MARCA, JSON.stringify({ activo: true, motor: m.nombre, t: meta.t })); } catch (e) {}
    A._fresh = false; A._meta = false;
  } else { try { await m.escribirMeta(meta); } catch (e) {} }   // solo sirve para saber la generación más alta escrita
  A._metaActual = meta;
  await gancho('tras-meta');
  A._cur = destino; A._gen = gen; A._genMax = gen; A._jb = 0; A._jn = 0; A._forzar = false; A._S = S; A._hex = hexAhora;
  A._core = coreAhora; A._lg = lg; A._proximaCopia = 0; A._espera = ESPERA_MIN; A.copiaPendiente = null; A.info.copiaPendiente = '';
  return true;
}

/* ---------- Rescates, volcado y lecturas de diagnóstico ---------- */
A.volcado = () => A._m ? volcadoSeguro(A._m) : Promise.resolve(null);
/* Copia aparte pedida por la app (antes de una recuperación). '' si no se ha podido o se ha llegado al límite (motivo 'limite') */
A.guardarRescate = async function (txt) { A.motivo = ''; if (!A._m) return ''; try { return await guardarRescateEn(A._m, txt, false); } catch (e) { A.motivo = msg(e); return ''; } };
A.listarRescates = async function () { if (!A._m) return []; try { return await A._m.listarRescates(); } catch (e) { return []; } };
A.leerRescate = k => A._m ? A._m.leerRescate(k) : Promise.resolve(null);
/* Solo lo pide el usuario, una copia cada vez, y solo copias de rescate (nunca la copia de referencia ni las de datos) */
A.borrarRescate = async function (k) {
  if (!/^rescate-[0-9a-z-]+$/i.test(k)) throw new Error('solo se pueden borrar copias de rescate');
  if (!A._m || A.soloLectura) throw new Error('no se puede borrar desde aquí');
  await A._m.borrarRescate(k);
};
A.medidas = MEDIDAS;
A.limitesRescate = { cantidad: RESCATES_MAX, bytes: RESCATES_MAX_BYTES };
/* Lo que se leería ahora mismo del almacén (para pruebas y diagnóstico; no cambia nada) */
A.leerGuardado = async function () { if (!A._m) return null; const r = await leerAlmacen(A._m, A._metaActual); return r.S ? JSON.stringify(r.S) : null; };
/* La app crea su propio objeto a partir de lo leído (fix): se reconoce como el mismo estado para seguir con el diario */
A.vincular = function (S) { if (A._S && S && S.hex === A._S.hex) { A._S = S; A._hex = S.hex; } };
A.leerAntiguo = leerAntiguo;
A._probar = { motorIDB, motorNativo, leerAlmacen, entradasDe, valida, registro, mezclarAntiguo, ascii };

window.TMStore = A;
})();
