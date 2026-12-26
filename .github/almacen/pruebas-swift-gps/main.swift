import Foundation

/* Pruebas de TraceGeoLista.swift en macOS. No es un iPhone: el móvil bloqueado se imita quitando el permiso de lectura. */
var fallos = 0, total = 0
func prueba(_ nombre: String, _ ok: Bool, _ detalle: String = "") {
    total += 1
    if !ok { fallos += 1 }
    print("\(ok ? "CORRECTO" : "FALLA   ")  \(nombre)\(detalle.isEmpty ? "" : "  — \(detalle)")")
}
let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("tracegeo-\(UUID().uuidString)", isDirectory: true)
try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
var contador = 0
func nueva() -> URL { contador += 1; return dir.appendingPathComponent("lista-\(contador).txt") }
func p(_ i: Int) -> [String: Any] { ["la": 40.4168, "ln": -3.7 + Double(i) / 1000, "ac": 8.0, "t": 1_800_000_000_000.0 + Double(i) * 20000] }
func toma(_ l: TraceGeoLista, _ after: Int = 0, _ max: Int = 400) -> [[String: Any]] { l.take(b: l.id, after: after, max: max)?["points"] as? [[String: Any]] ?? [] }
func nums(_ a: [[String: Any]]) -> [Int] { a.compactMap { $0["n"] as? Int } }
func permisos(_ u: URL, _ m: Int) { try? FileManager.default.setAttributes([.posixPermissions: m], ofItemAtPath: u.path) }

do {
    let u = nueva(); var l = TraceGeoLista(url: u); let id = l.id
    for i in 0..<10 { l.add([p(i)]) }
    let a = toma(l), b = toma(l)
    prueba("Entregar no borra: dos lecturas dan lo mismo", nums(a).count == 10 && nums(a) == nums(b))
    prueba("Números siempre crecientes", zip(nums(a), nums(a).dropFirst()).allSatisfy { $0 < $1 })
    l = TraceGeoLista(url: u)
    prueba("Al reabrir siguen los 10 y la misma lista", nums(toma(l)) == nums(a) && l.id == id)
    prueba("Las coordenadas vuelven idénticas", (toma(l)[7]["ln"] as? Double) == (p(7)["ln"] as? Double))
    l.ack(b: id, n: nums(a)[3])
    prueba("ack borra solo hasta ese punto", nums(toma(l)) == Array(nums(a)[4...]))
    l.ack(b: "otra", n: nums(a)[9])
    prueba("Un ack de otra lista no borra nada", l.pendientes == 6)
    l = TraceGeoLista(url: u)
    prueba("Al reabrir, lo usado no vuelve", nums(toma(l)) == Array(nums(a)[4...]))
    let r = l.take(b: id, after: 0, max: 2)
    prueba("Por tandas avisa de que hay más", (r?["points"] as? [[String: Any]])?.count == 2 && (r?["more"] as? Bool) == true)
    prueba("Con el identificador de otro móvil se entrega todo", (l.take(b: "otro", after: Int.max, max: 400)?["points"] as? [[String: Any]])?.count == 6)
    l.ack(b: id, n: nums(a)[9]); l = TraceGeoLista(url: u); l.add([p(20)])
    prueba("Tras vaciarla no se reutilizan números", (nums(toma(l)).first ?? 0) > nums(a)[9] && l.pendientes == 1)
}
do {
    let u = nueva(); var l = TraceGeoLista(url: u); for i in 0..<5 { l.add([p(i)]) }
    let h = try FileHandle(forWritingTo: u); let fin = try h.seekToEnd(); try h.truncate(atOffset: fin - 12); try h.close()
    l = TraceGeoLista(url: u); l.add([p(9)]); l = TraceGeoLista(url: u)
    prueba("Última línea cortada: se pierde solo esa y lo siguiente se guarda bien", l.pendientes == 5)
}
do {
    let u = nueva(); var l = TraceGeoLista(url: u); for i in 0..<5 { l.add([p(i)]) }
    let antes = try Data(contentsOf: u); permisos(u, 0)
    l = TraceGeoLista(url: u); l.add([p(5)]); l.add([p(6)])
    prueba("Sin poder leer: take responde «ahora no» y los puntos esperan", l.take(b: "", after: 0, max: 400) == nil && l.pendientes == 2)
    permisos(u, 0o600)
    prueba("Mientras tanto el archivo no se toca", try Data(contentsOf: u) == antes)
    prueba("Al poder leer se juntan los 7", toma(l).count == 7 && TraceGeoLista(url: u).pendientes == 7)
}
do {
    let u = nueva(); let l = TraceGeoLista(url: u); l.add([p(0)])
    permisos(u, 0o400); permisos(dir, 0o500); l.add([p(1)])
    prueba("Si no se puede escribir, el punto sigue en memoria y se avisa", l.pendientes == 2 && l.sinGuardar)
    permisos(dir, 0o700); permisos(u, 0o600); l.add([p(2)])
    prueba("Al poder escribir se guarda todo", !l.sinGuardar && TraceGeoLista(url: u).pendientes == 3)
}
do {
    let u = nueva(); var ms = 1_800_000_000_000.0; let l = TraceGeoLista(url: u, maximo: 1000, reloj: { ms += 1; return ms })
    l.add([p(-1)], fijo: true)
    for i in 0..<5000 { l.add([p(i)]) }
    let t = toma(l, 0, 9999)
    let ln = t.compactMap { $0["ln"] as? Double }
    prueba("Lista llena: se aligera sin perder el principio ni el final", l.pendientes <= 1000 && ln.first == p(-1)["ln"] as? Double && ln.last == p(4999)["ln"] as? Double && ln.count > 400, "\(ln.count) puntos")
    prueba("Reabierta es igual", nums(toma(TraceGeoLista(url: u), 0, 9999)) == nums(t))
}
do {
    let u = nueva(); let l = TraceGeoLista(url: u); let t0 = Date()
    for i in 0..<6000 { l.add([p(i)]); if i % 10 == 9 { l.ack(b: l.id, n: nums(toma(l)).last ?? 0) } }
    let tam = (try FileManager.default.attributesOfItem(atPath: u.path)[.size] as? NSNumber)?.intValue ?? -1
    prueba("6.000 puntos ya usados: el archivo se limpia solo", tam < 300_000 && l.pendientes == 0, "\(tam) bytes, \(String(format: "%.2f", Date().timeIntervalSince(t0))) s")
}
permisos(dir, 0o700); try? FileManager.default.removeItem(at: dir)
print("\nLista del GPS (Swift en macOS): \(total - fallos) de \(total) correctas")
exit(fallos == 0 ? 0 : 1)
