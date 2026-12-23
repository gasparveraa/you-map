/* Trace Map · Almacén seguro (etapa 2 del plan de protección de datos)
 *
 * Dónde se guarda:
 *   - iPhone (app): archivos propios en Application Support/TraceMap (plugin nativo TraceStore).
 *   - Web: IndexedDB (base de datos «tracemap-almacen»).
 *   - Si ninguno de los dos está disponible: se sigue con localStorage (youmap-v1), como en la etapa 1.
 *
 * Cómo se guarda:
 *   - Dos copias completas independientes, A y B. Cada copia lleva cabecera con formato, generación,
 *     longitudes y suma de comprobación. Se escribe siempre en la copia que NO es la vigente; la vigente
 *     no se toca hasta que la nueva se ha vuelto a leer y comprobar.
 *   - Diario de cambios por copia (diario-A, diario-B): cada guardado normal solo apunta lo que ha cambiado
 *     (campos completos que cambian y hexágonos tocados, con su valor final). Cada entrada lleva su suma de
 *     comprobación y la generación de la copia a la que se aplica. Cada cierto tamaño se hace una copia
 *     completa nueva en la otra ranura.
 *   - Al abrir: copia válida más nueva + su diario. Si la más nueva está dañada: la anterior + su diario +
 *     el diario de la dañada (que parte del mismo estado). Si las dos están dañadas: no se empieza vacío.
 *
 * Migración desde youmap-v1: se copia el objeto tal cual (todos los campos, sin transformar ninguno), se vuelve
 * a leer y se compara campo a campo y por recuentos. Solo entonces se marca el almacén como activo. Hasta ese
 * momento la app sigue usando youmap-v1. youmap-v1 y youmap-v1-hex10 no se borran ni se modifican.
 *
 * Nunca se borra nada salvo entradas del diario que ya están dentro de una copia completa comprobada.
 */
(function () {
'use strict';
const FMT = 1;                         // formato del almacén
const LEGACY = 'youmap-v1';            // localStorage de antes (no se borra ni se cambia)
const MARCA = 'youmap-v1-almacen';     // marca pequeña en localStorage: «los datos viven ya en el almacén nuevo»
const DIARIO_MAX_BYTES = 4e6, DIARIO_MAX_ENTRADAS = 400, CELDAS_MAX_DIARIO = 20000;
const CH = 1 << 20;                    // trozos de 1 M caracteres al hablar con el iPhone

/* ---------- Suma de comprobación (cyrb53, dos vueltas de 53 bits) ---------- */
function h53(str, seed) {
  let h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
  for (let i = 0, ch; i < str.length; i++) { ch = str.charCodeAt(i); h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677); }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507); h1 ^= Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507); h2 ^= Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}
const suma = s => h53(s, 0) + '.' + h53(s, 0x9e3779b9) + '.' + s.length;

/* ---------- Copia completa: el estado se parte en «core» (todo menos hex) y «hex» ---------- */
function partir(o) {
  const core = {}; for (const k of Object.keys(o)) if (k !== 'hex') core[k] = o[k];
  return { core: JSON.stringify(core), hex: o.hex === undefined ? '' : JSON.stringify(o.hex) };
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

/* ---------- Comparación campo a campo y recuentos (para la migración y las pruebas) ---------- */
const J = v => v === undefined ? undefined : JSON.stringify(v);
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

/* ---------- Copia rescatable de un texto (para trozos dañados) ---------- */
function bytesUtf8(s) { let b = 0; for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); b += c < 0x80 ? 1 : c < 0x800 ? 2 : (c >= 0xd800 && c < 0xdc00) ? (i++, 4) : 3; } return b; }

/* =========================================================================================================
 * Motores: misma interfaz para IndexedDB y para los archivos del iPhone
 *   leerCopia(L) -> registro | null (no existe) | {roto: texto} (existe pero no se entiende)
 *   escribirCopia(L, reg)  · leerDiario(L) -> [líneas] · anotar(L, línea) · vaciarDiario(L)
 *   leerMeta() · escribirMeta(o) · guardarRescate(nombre, texto) · leerRescate(nombre) · volcado()
 * ========================================================================================================= */
function motorIDB() {
  let db;
  const req = r => new Promise((ok, ko) => { r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); });
  const tx = (stores, modo, fn) => new Promise((ok, ko) => {
    let t; try { t = db.transaction(stores, modo, modo === 'readwrite' ? { durability: 'strict' } : undefined); } catch (e) { try { t = db.transaction(stores, modo); } catch (e2) { ko(e2); return; } }
    let res; Promise.resolve(fn(t)).then(v => { res = v; }, e => { try { t.abort(); } catch (x) {} ko(e); });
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
    leerCopia: L => tx(['copias'], 'readonly', t => req(t.objectStore('copias').get(L))).then(v => v === undefined ? null : v),
    escribirCopia: (L, reg) => tx(['copias'], 'readwrite', t => { t.objectStore('copias').put(reg, L); }),
    leerDiario: L => tx(['diario'], 'readonly', t => req(t.objectStore('diario').getAll(IDBKeyRange.bound([L, 0], [L, Infinity])))),
    anotar: (L, s, linea) => tx(['diario'], 'readwrite', t => { t.objectStore('diario').put(linea, [L, s]); }),
    vaciarDiario: L => tx(['diario'], 'readwrite', t => { t.objectStore('diario').delete(IDBKeyRange.bound([L, 0], [L, Infinity])); }),
    leerMeta: () => tx(['meta'], 'readonly', t => req(t.objectStore('meta').get('estado'))).then(v => v || null),
    escribirMeta: o => tx(['meta'], 'readwrite', t => { t.objectStore('meta').put(o, 'estado'); }),
    guardarRescate: (k, txt) => tx(['rescate'], 'readwrite', t => { t.objectStore('rescate').put(txt, k); }),
    leerRescate: k => tx(['rescate'], 'readonly', t => req(t.objectStore('rescate').get(k))),
    async volcado() {
      const o = { motor: 'idb', meta: await this.leerMeta(), copias: {}, diario: {} };
      for (const L of 'AB') { o.copias[L] = await this.leerCopia(L); o.diario[L] = await this.leerDiario(L); }
      return JSON.stringify(o);
    },
  };
}

function motorNativo(P) {
  /* Archivos (Application Support/TraceMap): copia-A.tm, copia-B.tm, diario-A.tm, diario-B.tm, estado.tm, rescate-*.tm
     El plugin escribe a un .tmp y lo cambia de nombre de golpe (rename atómico) al confirmar; el diario se añade al final con fsync. */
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
    async leerCopia(L) { const t = await leer('copia-' + L + '.tm'); return t === null || t === '' ? null : copiaDe(t); },
    escribirCopia: (L, reg) => escribir('copia-' + L + '.tm', copiaTxt(reg)),
    async leerDiario(L) { const t = await leer('diario-' + L + '.tm'); return t ? t.split('\n').filter(x => x) : []; },
    /* cada línea empieza en una línea nueva: si una escritura anterior quedó cortada, no estropea la siguiente */
    anotar: (L, s, linea) => P.append({ name: 'diario-' + L + '.tm', data: '\n' + linea + '\n' }),
    vaciarDiario: L => escribir('diario-' + L + '.tm', ''),
    async leerMeta() { const t = await leer('estado.tm'); if (!t) return null; try { return JSON.parse(t); } catch (e) { return { roto: t }; } },
    escribirMeta: o => escribir('estado.tm', JSON.stringify(o)),
    guardarRescate: (k, txt) => escribir(k + '.tm', txt),
    leerRescate: k => leer(k + '.tm'),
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
 * Motor de guardado
 * ========================================================================================================= */
const A = {
  FMT, modo: 'antiguo', motor: '', motivo: '', info: {}, soloLectura: false,
  _m: null, _cur: '', _gen: 0, _seq: 0, _jb: 0, _jn: 0, _core: new Map(), _S: null, _hex: null, _fresh: false, _forzar: false,
  _cola: Promise.resolve(), _pend: null, _ult: null, _dirty: null,
  suma, partir, unir, diferencias, recuentos,
};

async function elegirMotor() {
  const C = window.Capacitor;
  if (C && C.isNativePlatform && C.isNativePlatform()) {
    const P = (C.Plugins && C.Plugins.TraceStore) || (C.registerPlugin && C.registerPlugin('TraceStore'));
    if (P) { const m = motorNativo(P); try { await m.abrir(); return m; } catch (e) { A.info.nativoNo = String(e && e.message || e); } }
  }
  if (window.indexedDB) { const m = motorIDB(); try { await m.abrir(); return m; } catch (e) { A.info.idbNo = String(e && e.message || e); } }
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

function aplicarDiario(o, lineas, base, desde) {
  let ok = 0, malas = 0, ultimaMala = false, seq = desde;
  const ents = [];
  for (const ln of lineas) {
    const i = ln.indexOf(' '); if (i < 0) { malas++; ultimaMala = true; continue; }
    const h = ln.slice(0, i), js = ln.slice(i + 1);
    if (suma(js) !== h) { malas++; ultimaMala = true; continue; }
    let e; try { e = JSON.parse(js); } catch (x) { malas++; ultimaMala = true; continue; }
    ultimaMala = false; if (e.b === base) ents.push(e);
  }
  ents.sort((a, b) => a.s - b.s);
  for (const e of ents) {
    if (e.s <= seq) continue;
    for (const k in (e.c || {})) o[k] = JSON.parse(e.c[k]);
    for (const k of (e.d || [])) delete o[k];
    if (e.x) { if (!o.hex || typeof o.hex !== 'object') o.hex = {}; for (const c in e.x) { if (e.x[c] === null) delete o.hex[c]; else o.hex[c] = e.x[c]; } }
    seq = e.s; ok++;
  }
  return { ok, malas, malasEnMedio: malas - (ultimaMala ? 1 : 0), seq };
}

async function leerAlmacen(m) {
  const cop = {};
  for (const L of 'AB') {
    let r = null, e = '';
    try { r = await m.leerCopia(L); } catch (x) { e = 'lectura'; }
    cop[L] = { L, r, err: r === null ? (e || 'no') : (r.roto !== undefined ? 'roto' : valida(r)) };
  }
  if (cop.A.err === 'no' && cop.B.err === 'no') return { vacio: true };
  if (['A', 'B'].some(L => cop[L].err === 'nueva')) return { nueva: true, cop };
  const buenas = ['A', 'B'].filter(L => !cop[L].err).sort((a, b) => cop[b].r.hdr.gen - cop[a].r.hdr.gen);
  if (!buenas.length) return { danado: true, cop };
  const X = cop[buenas[0]], otra = X.L === 'A' ? 'B' : 'A';
  const o = unir(X.r.core, X.r.hex);
  const d1 = aplicarDiario(o, await m.leerDiario(X.L).catch(() => []), X.r.hdr.gen, 0);
  let d2 = { ok: 0, malas: 0, malasEnMedio: 0, seq: d1.seq }, respaldo = false;
  if (cop[otra].err && cop[otra].err !== 'no') {
    /* la otra copia (más nueva) está dañada: su diario parte del mismo estado que acabamos de reconstruir */
    respaldo = true;
    d2 = aplicarDiario(o, await m.leerDiario(otra).catch(() => []), X.r.hdr.gen + 1, d1.seq);
  }
  return { S: o, cur: X.L, gen: X.r.hdr.gen, seq: Math.max(d1.seq, d2.seq), respaldo, otraDanada: !!(cop[otra].err && cop[otra].err !== 'no'),
           diario: { aplicadas: d1.ok + d2.ok, malas: d1.malas + d2.malas, malasEnMedio: d1.malasEnMedio + d2.malasEnMedio },
           jb: 0, hdr: X.r.hdr };
}

/* Copia la cabecera y prepara el estado interno a partir de lo leído */
function adoptar(r, S) {
  A._cur = r.cur; A._gen = r.gen; A._seq = r.seq; A._jb = 0; A._jn = 0; A._S = S; A._hex = S.hex;
  A._core = new Map(); for (const k of Object.keys(S)) if (k !== 'hex') A._core.set(k, J(S[k]));
}

/* ---------- Migración desde youmap-v1 ---------- */
async function migrar(m, ant) {
  const obj = ant.S;
  const p = partir(obj), reg = registro(1, p.core, p.hex, { mig: 1 });
  await m.escribirCopia('A', reg);
  const back = await m.leerCopia('A');
  if (valida(back)) throw new Error('la copia migrada no se ha podido comprobar (' + valida(back) + ')');
  const leido = unir(back.core, back.hex);
  const dif = diferencias(obj, leido);
  if (dif.length) throw new Error('campos distintos tras copiar: ' + dif.join(', '));
  const antes = recuentos(obj), despues = recuentos(leido);
  if (J(antes) !== J(despues)) throw new Error('recuentos distintos tras copiar');
  /* también contra el texto original, por si el objeto en memoria no fuera idéntico a lo guardado */
  const deTexto = JSON.parse(ant.raw), dif2 = diferencias(deTexto, leido);
  if (dif2.length) throw new Error('distinto del texto original: ' + dif2.join(', '));
  await m.vaciarDiario('A'); await m.vaciarDiario('B');
  const meta = { activo: true, fmt: FMT, desde: LEGACY, t: Date.now(), largoOriginal: ant.raw.length, sumaOriginal: suma(ant.raw), recuentos: antes };
  await m.escribirMeta(meta);
  const mb = await m.leerMeta();
  if (!mb || !mb.activo || mb.sumaOriginal !== meta.sumaOriginal) throw new Error('no se ha podido comprobar la marca de migración');
  try { localStorage.setItem(MARCA, JSON.stringify({ activo: true, motor: m.nombre, t: meta.t })); } catch (e) {}
  return { S: leido, recuentos: antes };
}

/* =========================================================================================================
 * Arranque: devuelve qué datos usar y en qué modo. Nunca lanza.
 *   {modo:'nuevo'|'antiguo', S?, raw?, lock?, fresh?, migrado?, recuperado?, err?}
 * ========================================================================================================= */
A.abrir = async function () {
  try { return await abrir(); } catch (e) { A.info.error = String(e && e.message || e); const ant = leerAntiguo(); A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo', err: A.info.error }, ant); }
};
async function abrir() {
  const m = await elegirMotor();
  const mk = marca();
  if (!m) {
    A.modo = 'antiguo';
    /* el almacén nuevo estaba activo pero ahora no se puede abrir: no se usa youmap-v1 como si fuera lo último */
    if (mk && mk.activo) return { modo: 'antiguo', lock: 'almacen', raw: null, err: A.info.nativoNo || A.info.idbNo || 'sin almacén' };
    return Object.assign({ modo: 'antiguo' }, leerAntiguo());
  }
  A._m = m; A.motor = m.nombre;
  if (m.nombre === 'idb' && !(await pedirCerrojo())) A.soloLectura = true;
  let meta = null; try { meta = await m.leerMeta(); } catch (e) { meta = { roto: 'lectura' }; }
  if (meta && meta.fmt > FMT) { A.modo = 'nuevo'; return { modo: 'nuevo', lock: 'nueva' }; }
  const r = await leerAlmacen(m);
  if (r.nueva) { A.modo = 'nuevo'; return { modo: 'nuevo', lock: 'nueva' }; }
  /* ¿El almacén ya era el bueno? Sí si lo dice su estado o la marca, o si tiene algo más que la primera copia de una
     migración que no llegó a terminar. Solo en ese último caso (o si está vacío) se vuelve a leer youmap-v1. */
  const migracionAMedias = r.S && r.gen === 1 && r.hdr && r.hdr.mig === 1 && r.seq === 0;
  const activo = (meta && meta.activo) || (mk && mk.activo) || r.danado || (r.S && !migracionAMedias);
  if (activo) {
    A.modo = 'nuevo';
    if (!r.S) { A.info.danado = true; return { modo: 'nuevo', lock: 'almacen', raw: await m.volcado().catch(() => null), meta }; }
    adoptar(r, r.S);
    if (!(meta && meta.activo)) A._meta = true;   // se vuelve a escribir el estado en el próximo guardado
    if (r.otraDanada) A._forzar = true;          // rehacer cuanto antes la copia dañada (nunca la buena)
    if (A.soloLectura) return { modo: 'nuevo', S: r.S, lock: 'pestana' };
    return { modo: 'nuevo', S: r.S, recuperado: r.respaldo || r.diario.malasEnMedio ? r : null, diario: r.diario };
  }
  /* Almacén sin activar: se lee youmap-v1 como en la etapa 1 y, si se puede, se migra */
  const ant = leerAntiguo();
  if (ant.lock) { A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo' }, ant); }
  if (A.soloLectura) { A.modo = 'antiguo'; return Object.assign({ modo: 'antiguo', lock: 'pestana' }, ant); }
  if (ant.fresh) { A.modo = 'nuevo'; A._fresh = true; return { modo: 'nuevo', fresh: true }; }
  try {
    const rm = await migrar(m, ant);
    adoptar({ cur: 'A', gen: 1, seq: 0 }, rm.S);
    A.modo = 'nuevo';
    return { modo: 'nuevo', S: rm.S, migrado: rm.recuentos };
  } catch (e) {
    A.modo = 'antiguo'; A.info.migracion = String(e && e.message || e);
    return Object.assign({ modo: 'antiguo', migErr: A.info.migracion }, ant);
  }
}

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
      /* usuario nuevo: antes del primer guardado se comprueba que youmap-v1 siga vacío (etapa 1) */
      let ya = null; try { ya = localStorage.getItem(LEGACY); } catch (e) { ya = '?'; }
      if (ya !== null) { A.motivo = 'found'; for (const c of tomadas) dirtySet.add(c); return false; }
    }
    const nuevo = A._fresh || !A._cur || A._meta;
    if (nuevo || A._forzar || S !== A._S || S.hex !== A._hex || tomadas.length > CELDAS_MAX_DIARIO || A._jb > DIARIO_MAX_BYTES || A._jn > DIARIO_MAX_ENTRADAS)
      return await copia(S, tomadas, nuevo);
    return await anotarCambios(S, tomadas);
  } catch (e) {
    for (const c of tomadas) dirtySet.add(c);
    A.motivo = (e && (e.name === 'QuotaExceededError' || /quota|space|espacio/i.test(e.message || ''))) ? 'QuotaExceededError' : (e && e.name) || 'error';
    A.info.ultimoError = String(e && e.message || e);
    return false;
  }
}

/* Cambios desde lo último guardado, calculados en este mismo instante (sin esperas):
   campos completos que han cambiado y valor final de los hexágonos tocados */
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
  /* hexágonos: los apuntados y, si se ha sustituido el mapa entero, todos los que difieran del anterior */
  const set = new Set(tomadas);
  if (S.hex !== A._hex) { const nu = S.hex || {}, vi = A._hex || {}; for (const cc in nu) if (nu[cc] !== vi[cc]) set.add(cc); for (const cc in vi) if (!(cc in nu)) set.add(cc); }
  for (const cc of set) { const v = S.hex ? S.hex[cc] : undefined; x[cc] = v === undefined ? null : v; hay = true; }
  return { hay, c, d, x, n: set.size, coreAhora };
}
function entrada(ch) {
  const e = { s: A._seq + 1, b: A._gen }; if (Object.keys(ch.c).length) e.c = ch.c; if (ch.d.length) e.d = ch.d; if (ch.n) e.x = ch.x;
  const js = JSON.stringify(e); return { e, linea: suma(js) + ' ' + js };
}
async function anotarCambios(S, tomadas) {
  const ch = cambios(S, tomadas);
  if (!ch.hay) return true;
  const { e, linea } = entrada(ch);
  await A._m.anotar(A._cur, e.s, linea);
  A._seq = e.s; A._jb += linea.length; A._jn++;
  A._core = ch.coreAhora;          // lo que se ha escrito es justo lo calculado arriba
  return true;
}

/* Copia completa en la ranura que no es la vigente; la vigente no se toca hasta comprobar la nueva */
async function copia(S, tomadas, nuevo) {
  const m = A._m;
  /* Todo se calcula en el mismo instante (sin esperas): la última entrada del diario vigente y la copia nueva
     describen exactamente el mismo estado. Así, si la copia nueva se dañara, la anterior + su diario llegan al mismo punto. */
  const ch = A._cur ? cambios(S, tomadas) : null;
  const p = partir(S), hexAhora = S.hex;
  const coreAhora = new Map(); for (const k of Object.keys(S)) if (k !== 'hex') { const j = J(S[k]); if (j !== undefined) coreAhora.set(k, j); }
  const destino = A._cur === 'A' ? 'B' : 'A', gen = A._gen + 1;
  const reg = registro(gen, p.core, p.hex);
  let enDiario = false;
  if (ch && ch.hay) {
    const { e, linea } = entrada(ch); await m.anotar(A._cur, e.s, linea);
    /* los cambios ya están a salvo en el diario de la copia vigente */
    A._seq = e.s; A._jb += linea.length; A._jn++; A._core = ch.coreAhora; A._S = S; A._hex = hexAhora; enDiario = true;
  } else if (ch && !nuevo) enDiario = true;   // no había nada nuevo que apuntar: lo guardado ya estaba a salvo
  try {
    await m.escribirCopia(destino, reg);
    const back = await m.leerCopia(destino);
    const err = valida(back);
    if (err || back.hdr.gen !== gen || back.hdr.h !== reg.hdr.h) throw new Error('la copia nueva no ha pasado la comprobación (' + (err || 'distinta') + ')');
  } catch (e) {
    /* Si los cambios ya están en el diario, están guardados: solo falta la copia completa, que se reintentará.
       La copia vigente y su diario siguen intactos. Si no hay diario que los recoja, el guardado ha fallado. */
    if (enDiario) { A._forzar = true; A.info.copiaPendiente = String(e && e.message || e); return true; }
    throw e;
  }
  A.info.copiaPendiente = '';
  /* comprobada: ahora sí es la vigente. El diario viejo de esa ranura ya no sirve (es de otra generación) */
  try { await m.vaciarDiario(destino); } catch (e) {}
  if (nuevo) {
    const meta = { activo: true, fmt: FMT, desde: A._fresh ? null : 'almacen', t: Date.now() };
    await m.escribirMeta(meta);
    const mb = await m.leerMeta(); if (!mb || !mb.activo) throw new Error('no se ha podido comprobar la marca');
    try { localStorage.setItem(MARCA, JSON.stringify({ activo: true, motor: m.nombre, t: meta.t })); } catch (e) {}
    A._fresh = false; A._meta = false;
  }
  A._cur = destino; A._gen = gen; A._jb = 0; A._jn = 0; A._forzar = false; A._S = S; A._hex = hexAhora;
  A._core = coreAhora;
  return true;
}

/* ---------- Rescate y volcado (para la pantalla de recuperación) ---------- */
A.volcado = () => A._m ? A._m.volcado() : Promise.resolve(null);
A.guardarRescate = async function (txt) {
  if (!A._m) return '';
  const k = 'rescate-' + Date.now();
  await A._m.guardarRescate(k, txt);
  const back = await A._m.leerRescate(k);
  return back === txt ? k : '';
};
/* Empezar de nuevo sobre un almacén dañado (lo decide el usuario, y solo tras guardar aparte lo dañado) */
A.reiniciar = function (S) { A.motivo = ''; A._meta = true; A._forzar = true; A._S = null; return A.guardar(S, new Set()); };
/* La app crea su propio objeto a partir de lo leído (fix): se reconoce como el mismo estado para seguir con el diario */
A.vincular = function (S) { if (A._S && S && S.hex === A._S.hex) { A._S = S; A._hex = S.hex; } };
A.leerAntiguo = leerAntiguo;
A._probar = { motorIDB, motorNativo, leerAlmacen, aplicarDiario, valida, registro, bytesUtf8 };

window.TMStore = A;
})();
