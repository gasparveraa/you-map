import Foundation

/*
 Pruebas del código Swift de TraceStore.swift (TraceStoreFiles) en macOS, con el sistema de archivos real de Apple.
 No es un iPhone: sirve para comprobar que el código hace lo que dice (sustitución atómica, lectura tolerante,
 cortes en límites de carácter, F_FULLFSYNC, borrado limitado a rescates). Lo propio del iPhone (protección de
 datos, segundo plano, copia de iCloud) sigue pendiente de un iPhone real.
*/
var fallos = 0, total = 0
func prueba(_ nombre: String, _ ok: Bool, _ detalle: String = "") {
    total += 1
    if !ok { fallos += 1 }
    print("\(ok ? "CORRECTO" : "FALLA   ")  \(nombre)\(detalle.isEmpty ? "" : "  — \(detalle)")")
}
func leerTodo(_ f: TraceStoreFiles, _ n: String) throws -> String? {
    var off = 0, partes: [String] = [], trozos = 0
    repeat {
        let r = try f.get(n, off)
        if (r["exists"] as? Bool) != true { return nil }
        partes.append(r["data"] as? String ?? ""); trozos += 1
        off = r["next"] as? Int ?? -1
    } while off >= 0
    return partes.joined()
}

let dir = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("tracestore-\(UUID().uuidString)", isDirectory: true)
let f = TraceStoreFiles(dir: dir)
print("Carpeta: \(dir.path)")

do {
    // 1. Escribir y leer
    _ = try f.put("copia-A.tm", "hola ñandú 🌍", "all")
    prueba("Escribir y leer un archivo con ñ y emoji", try leerTodo(f, "copia-A.tm") == "hola ñandú 🌍")
    prueba("La escritura se fuerza con F_FULLFSYNC", f.ultimoForzado == "F_FULLFSYNC", "usado: \(f.ultimoForzado)")

    // 2. Escritura a medias (begin + more sin commit): el archivo anterior no cambia
    _ = try f.put("copia-A.tm", "NUEVO-1 ", "begin")
    _ = try f.put("copia-A.tm", "NUEVO-2 ", "more")
    prueba("Una escritura sin terminar no toca el archivo anterior", try leerTodo(f, "copia-A.tm") == "hola ñandú 🌍")
    _ = try f.put("copia-A.tm", "otra ", "begin")
    _ = try f.put("copia-A.tm", "versión", "commit")
    prueba("Al terminar, el archivo se sustituye entero", try leerTodo(f, "copia-A.tm") == "otra versión")
    let tmps = (try FileManager.default.contentsOfDirectory(atPath: dir.path)).filter { $0.hasSuffix(".tmp") }
    prueba("No queda ningún temporal tras terminar", tmps.isEmpty, "\(tmps)")

    // 3. Archivo grande con emoji justo en los límites de 4 MB
    var grande = ""
    let unidad = String(repeating: "a", count: 4 * 1024 * 1024 - 2) + "🌍ñé"
    grande = unidad + unidad + "fin"
    _ = try f.put("copia-B.tm", String(grande.prefix(1_000_000)), "begin")
    var resto = String(grande.dropFirst(1_000_000))
    while resto.count > 1_000_000 { _ = try f.put("copia-B.tm", String(resto.prefix(1_000_000)), "more"); resto = String(resto.dropFirst(1_000_000)) }
    _ = try f.put("copia-B.tm", resto, "commit")
    let leido = try leerTodo(f, "copia-B.tm")
    prueba("Archivo de \(grande.utf8.count / 1_048_576) MB con emoji en los cortes de 4 MB se lee idéntico", leido == grande, "leídos \(leido?.utf8.count ?? -1) bytes")

    // 4. Diario con bytes UTF-8 rotos en medio: solo se estropea esa línea
    let ok1 = "\nlinea-1 ñ\n", ok3 = "\nlinea-3 🌍\n"
    _ = try f.append("diario-A.tm", ok1)
    let u = dir.appendingPathComponent("diario-A.tm")
    let h = try FileHandle(forWritingTo: u); try h.seekToEnd()
    try h.write(contentsOf: Data([0x0A]) + Data("linea-2 ".utf8) + Data([0xF0, 0x9F, 0x8C]))   // emoji cortado a mitad
    try h.close()
    _ = try f.append("diario-A.tm", ok3)
    let d = try leerTodo(f, "diario-A.tm") ?? ""
    let lineas = d.split(separator: "\n").map(String.init)
    prueba("Un emoji cortado por bytes no hace fallar la lectura del diario", lineas.count == 3, "líneas: \(lineas)")
    prueba("Las líneas buenas antes y después siguen intactas", lineas.first == "linea-1 ñ" && lineas.last == "linea-3 🌍")
    prueba("La línea rota se lee con U+FFFD (su suma no cuadrará)", lineas.count == 3 && lineas[1].contains("\u{FFFD}"))

    // 5. Diario cortado al final por bytes (como tras un corte de luz)
    _ = try f.append("diario-B.tm", "\nentrada-1\n")
    let hb = try FileHandle(forWritingTo: dir.appendingPathComponent("diario-B.tm")); try hb.seekToEnd()
    try hb.write(contentsOf: Data("\nentrada-2 é".utf8).dropLast(1)); try hb.close()
    let db = try leerTodo(f, "diario-B.tm") ?? ""
    prueba("Un diario cortado a mitad de carácter al final se sigue leyendo", db.hasPrefix("\nentrada-1\n") && db.contains("entrada-2"))

    // 6. Trozo de lectura que acaba en basura de continuación (no debe retroceder sin límite)
    let basura = Data(repeating: 0x80, count: 4 * 1024 * 1024 + 10)
    FileManager.default.createFile(atPath: dir.appendingPathComponent("raro.tm").path, contents: basura)
    let raro = try leerTodo(f, "raro.tm")
    prueba("Un archivo lleno de bytes no válidos se lee sin colgarse ni fallar", raro != nil)

    // 7. Vacío, inexistente, nombre no válido, posición no válida
    _ = try f.put("vacio.tm", "", "all")
    prueba("Un archivo vacío existe y se lee como texto vacío", try leerTodo(f, "vacio.tm") == "")
    prueba("Un archivo que no existe devuelve «no existe»", try leerTodo(f, "nada.tm") == nil)
    var rechazado = false; do { _ = try f.put("../fuera.tm", "x", "all") } catch { rechazado = true }
    prueba("Rechaza nombres que salen de la carpeta", rechazado)
    rechazado = false; do { _ = try f.get("copia-A.tm", 999_999) } catch { rechazado = true }
    prueba("Rechaza una posición más allá del final", rechazado)

    // 8. Borrar: solo copias de rescate
    _ = try f.put("rescate-123.tm", "copia", "all")
    try f.remove("rescate-123.tm")
    prueba("Se puede borrar una copia de rescate", try leerTodo(f, "rescate-123.tm") == nil)
    for n in ["copia-A.tm", "diario-A.tm", "estado.tm", "base-abc.tm"] {
        rechazado = false; do { try f.remove(n) } catch { rechazado = true }
        prueba("No se puede borrar \(n)", rechazado && FileManager.default.fileExists(atPath: dir.appendingPathComponent(n).path) == (n != "estado.tm" && n != "base-abc.tm"))
    }

    // 9. Coste de forzar al disco (APFS de un Mac; en el iPhone habrá que medirlo)
    var t0 = Date()
    for i in 0..<100 { _ = try f.append("diario-tiempo.tm", "\nentrada \(i) con algo de texto\n") }
    let msAppend = Date().timeIntervalSince(t0) * 1000 / 100
    t0 = Date()
    let veinte = String(repeating: "x", count: 20 * 1024 * 1024)
    _ = try f.put("copia-tiempo.tm", veinte, "all")
    let msCopia = Date().timeIntervalSince(t0) * 1000
    print(String(format: "Medida (Mac, no iPhone): añadir al diario con F_FULLFSYNC %.1f ms de media; copia de 20 MB %.0f ms", msAppend, msCopia))
    prueba("Las medidas se han podido tomar", msAppend > 0 && msCopia > 0)
} catch {
    prueba("Sin errores inesperados", false, "\(error)")
}
try? FileManager.default.removeItem(at: dir)
print("Resumen: \(total - fallos) de \(total) correctas")
exit(fallos == 0 ? 0 : 1)
