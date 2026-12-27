import Foundation

/* Pruebas de TraceGeoCuaderno (TraceGeoRegistro.swift) en macOS. «Cierre de golpe» = se abandona el objeto y se crea otro. */
var fallos = 0, total = 0
func prueba(_ nombre: String, _ ok: Bool, _ detalle: String = "") {
    total += 1
    if !ok { fallos += 1 }
    print("\(ok ? "CORRECTO" : "FALLA   ")  \(nombre)\(detalle.isEmpty ? "" : "  — \(detalle)")")
}
let base = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("cuaderno-\(UUID().uuidString)", isDirectory: true)
func volcar(_ c: TraceGeoCuaderno) { if let t = c.textoPuntos() { c.escribe(t) } }

let a = base.appendingPathComponent("a", isDirectory: true)
var c = TraceGeoCuaderno(carpeta: a)
prueba("Empieza a cero", c.total == 0 && c.sinApuntar == 0 && c.leer().isEmpty)
for _ in 0..<27 { c.llegan(1, precision: 8); if c.sinApuntar >= 10 { volcar(c) } }
prueba("27 puntos: 20 apuntados y 7 esperando", c.total == 27 && c.sinApuntar == 7)
c = TraceGeoCuaderno(carpeta: a)
prueba("Tras un cierre de golpe se sabe que faltaban 7", c.total == 27 && c.sinApuntar == 7)
if let t = c.textoPuntos(trasCierre: true) { c.escribe(t) }
prueba("Se apuntan una sola vez", c.sinApuntar == 0 && c.leer().contains("con 7 puntos sin apuntar aquí (total 27)"))
c = TraceGeoCuaderno(carpeta: a)
prueba("Al volver a abrir no se repiten", c.sinApuntar == 0 && c.textoPuntos(trasCierre: true) == nil && c.total == 27)
c.escribe("app en pantalla")
c = TraceGeoCuaderno(carpeta: a)
prueba("Una línea sin puntos no cambia la cuenta", c.total == 27 && c.sinApuntar == 0)
try? FileManager.default.removeItem(at: c.urlCuenta)
c = TraceGeoCuaderno(carpeta: a)
prueba("Si falta el archivo de la cuenta, se usa la última apuntada", c.total == 27 && c.sinApuntar == 0)
c.borrar(); c.escribe("registro borrado")
c = TraceGeoCuaderno(carpeta: a)
prueba("Registro nuevo: la cuenta vuelve a cero", c.total == 0 && c.sinApuntar == 0)

let b = TraceGeoCuaderno(carpeta: base.appendingPathComponent("b", isDirectory: true), maximo: 5000)
for _ in 0..<3000 { b.llegan(1, precision: 5); if b.sinApuntar >= 10 { volcar(b) } }
let tam = b.leer().utf8.count
prueba("El archivo no crece sin límite y conserva la cuenta", tam < 6000 && b.total == 3000 && b.sinApuntar == 0 && TraceGeoCuaderno.ultimoTotal(b.leer()) == 3000, "\(tam) bytes")

// 1000 comparaciones, sin margen: el reloj que no cuenta el sueño se lee primero, así que el elegido debe ser igual o mayor
var peorAtraso = 0.0, anterior: UInt64 = 0, retrocede = false
for _ in 0..<1000 {
    let despierto = clock_gettime_nsec_np(CLOCK_UPTIME_RAW), elegido = TraceGeoCuaderno.encendidoDesdeHace()
    if elegido < despierto { peorAtraso = max(peorAtraso, Double(despierto - elegido) / 1e6) }
    if elegido < anterior { retrocede = true }
    anterior = elegido
}
let viejo = Double(clock_gettime_nsec_np(CLOCK_MONOTONIC)), ahora = Double(TraceGeoCuaderno.encendidoDesdeHace())
prueba("El reloj elegido nunca va por detrás del que no cuenta el sueño ni retrocede", peorAtraso == 0 && !retrocede,
       "peor atraso \(peorAtraso) ms; el reloj descartado (CLOCK_MONOTONIC) se desvía \(String(format: "%.3f", (viejo - ahora) / 1e6)) ms")
try? FileManager.default.removeItem(at: base)
print("\nRegistro del GPS (Swift en macOS): \(total - fallos) de \(total) correctas")
exit(fallos == 0 ? 0 : 1)
