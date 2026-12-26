import Foundation

/*
 Lista de posiciones del GPS pendientes de que la app las use (etapa 3).

 Regla principal: entregar un punto NO lo borra. Solo se borra cuando la app confirma, con ack(), que el progreso que
 lo incluye ya está guardado. Si la app se cierra a mitad, los puntos se entregan otra vez y la app se salta los que
 ya usó, porque el número del último punto usado va dentro del propio progreso.

 Archivo «tracegeo-lista.txt» (Application Support), una línea por apunte:
   B <identificador de esta lista>     P <número> <json>  punto     F <número> <json>  entrada en un lugar     A <número>  usado hasta aquí
 Solo se añade al final, así que un corte estropea como mucho la última línea. Se reescribe entero, sustituyéndolo
 de golpe, para limpiar lo ya usado.

 - Los números son la hora en milisegundos (siempre crecientes): aunque se perdiera la última escritura, no se
   reutiliza un número que la app ya haya visto.
 - Tras reiniciar el iPhone y hasta desbloquearlo por primera vez, iOS no deja leer el archivo. Mientras tanto los
   puntos esperan en memoria y el archivo NO se toca.
 - Si falla la escritura (sin espacio), los puntos siguen en memoria y se reintenta con el siguiente.
 - Con más de `maximo` puntos sin recoger no se tira el principio del camino: se quita uno de cada dos en la mitad
   más antigua. Las entradas en lugares no se quitan nunca.

 Se usa siempre desde el hilo principal.
*/
final class TraceGeoLista {
    private struct Punto { let n: Int; let fijo: Bool; let json: String }

    let url: URL
    private let maximo: Int
    private let reloj: () -> Double
    private var lista: [Punto] = []
    private var enEspera: [(p: [String: Any], fijo: Bool)] = []
    private var cargada = false
    private var reescribir = false
    private var ultimo = 0
    private var lineas = 0
    private(set) var id = ""
    private(set) var usados = 0
    /* La última escritura no se ha podido hacer: hay puntos solo en memoria */
    var sinGuardar: Bool { reescribir || !enEspera.isEmpty }
    var pendientes: Int { lista.count + enEspera.count }

    init(url: URL, maximo: Int = 60000, reloj: @escaping () -> Double = { Date().timeIntervalSince1970 * 1000 }) {
        self.url = url
        self.maximo = maximo
        self.reloj = reloj
        cargar()
    }

    // MARK: - Uso

    func add(_ puntos: [[String: Any]], fijo: Bool = false) {
        enEspera.append(contentsOf: puntos.map { (p: $0, fijo: fijo) })
        guard cargar() else { return }
        apuntarEspera()
    }

    /* Puntos posteriores a `after`, sin borrarlos. nil si ahora no se puede leer la lista */
    func take(b: String, after: Int, max: Int) -> [String: Any]? {
        guard cargar() else { return nil }
        apuntarEspera()
        let desde = b == id ? after : 0
        let resto = lista.filter { $0.n > desde }
        var out: [[String: Any]] = []
        for x in resto.prefix(max) {
            guard var p = TraceGeoLista.leerJSON(x.json) else { continue }
            p["n"] = x.n
            out.append(p)
        }
        return ["b": id, "ack": usados, "points": out, "more": resto.count > max]
    }

    /* La app ya tiene guardado todo hasta el punto n */
    func ack(b: String, n: Int) {
        guard cargar(), b == id, n > usados else { return }
        usados = n
        lista.removeAll { $0.n <= n }
        if lineas > 2 * lista.count + 1000 { reescribir = true }
        guardar("\nA \(n)\n", 1)
    }

    // MARK: - Archivo

    @discardableResult
    private func cargar() -> Bool {
        if cargada { return true }
        if FileManager.default.fileExists(atPath: url.path) {
            // Existe pero no se puede leer (iPhone sin desbloquear): se reintenta más tarde y no se escribe encima
            guard let d = try? Data(contentsOf: url) else { return false }
            for l in String(decoding: d, as: UTF8.self).split(separator: "\n") {
                lineas += 1
                let c = l.split(separator: " ", maxSplits: 2).map(String.init)
                guard c.count >= 2 else { continue }
                if c[0] == "B", UUID(uuidString: c[1]) != nil { id = c[1]; continue }
                guard let n = Int(c[1]) else { continue }
                if c[0] == "A" { usados = Swift.max(usados, n) }
                if (c[0] == "P" || c[0] == "F"), c.count == 3, TraceGeoLista.leerJSON(c[2]) != nil {
                    lista.append(Punto(n: n, fijo: c[0] == "F", json: c[2]))
                }
            }
            lista.removeAll { $0.n <= usados }
            ultimo = Swift.max(usados, lista.map { $0.n }.max() ?? 0)
        }
        if id.isEmpty { id = UUID().uuidString; reescribir = true }
        cargada = true
        return true
    }

    private func apuntarEspera() {
        if enEspera.isEmpty {
            if reescribir { guardar("", 0) }
            return
        }
        var texto = "", nuevas = 0
        for x in enEspera {
            guard JSONSerialization.isValidJSONObject(x.p), let d = try? JSONSerialization.data(withJSONObject: x.p) else { continue }
            ultimo = Swift.max(ultimo + 1, Int(reloj()))
            let p = Punto(n: ultimo, fijo: x.fijo, json: String(decoding: d, as: UTF8.self))
            lista.append(p)
            texto += TraceGeoLista.linea(p)
            nuevas += 1
        }
        enEspera.removeAll()
        if lista.count > maximo { aligerar() }
        guardar(texto, nuevas)
    }

    private func aligerar() {
        let mitad = lista.count / 2
        lista = lista.enumerated().filter { $0.offset >= mitad || $0.element.fijo || $0.offset % 2 == 0 }.map { $0.element }
        reescribir = true
    }

    private static func linea(_ p: Punto) -> String { "\n\(p.fijo ? "F" : "P") \(p.n) \(p.json)\n" }

    private static func leerJSON(_ s: String) -> [String: Any]? {
        (try? JSONSerialization.jsonObject(with: Data(s.utf8))) as? [String: Any]
    }

    /* Añade `texto` al final o, si hace falta, reescribe el archivo entero con lo que hay en memoria */
    private func guardar(_ texto: String, _ nuevas: Int) {
        if !reescribir {
            if anadir(texto) { lineas += nuevas; return }
            reescribir = true
        }
        var todo = "B \(id)\n"
        if usados > 0 { todo += "A \(usados)\n" }
        for p in lista { todo += TraceGeoLista.linea(p) }
        do {
            try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            // Legible con el móvil bloqueado una vez desbloqueado por primera vez tras encenderlo
            try Data(todo.utf8).write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
            lineas = lista.count + 2
            reescribir = false
        } catch {
            // Sigue en memoria; se reintenta con el próximo punto
        }
    }

    private func anadir(_ texto: String) -> Bool {
        guard let h = try? FileHandle(forWritingTo: url) else { return false }
        defer { try? h.close() }
        do {
            try h.seekToEnd()
            try h.write(contentsOf: Data(texto.utf8))
            return true
        } catch { return false }
    }
}
