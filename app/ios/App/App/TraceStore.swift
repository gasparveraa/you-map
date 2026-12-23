import Foundation
#if canImport(Capacitor)
import Capacitor
#endif
#if canImport(UIKit)
import UIKit
#endif

/*
 Almacén de Trace Map (etapa 2 + correcciones de la auditoría).

 Guarda archivos de texto propios de la app en Application Support/TraceMap. Toda la lógica de copias A/B,
 diario y comprobaciones está en lib/almacen.js; este archivo solo ofrece operaciones de archivo seguras:

   put(name, data, mode)  mode = "all" | "begin" | "more" | "commit"
                          Escribe en <name>.tmp. Con "all" o "commit" fuerza la escritura al almacenamiento
                          permanente (F_FULLFSYNC; si el sistema no lo admite, fsync) y sustituye <name> de golpe
                          con rename(2): o queda el archivo anterior entero o el nuevo entero. Después fuerza
                          también la carpeta, para que el cambio de nombre quede registrado.
   append(name, data)     Añade al final de <name> y lo fuerza al almacenamiento permanente (para el diario).
   get(name, offset)      Lee hasta 4 MB desde offset, cortando en un límite de carácter UTF-8. La lectura es
                          tolerante: un byte que no es UTF-8 válido se convierte en U+FFFD en vez de hacer fallar
                          toda la lectura (así una línea del diario cortada solo estropea esa línea).
                          Devuelve {exists, data, next (-1 si ha terminado), size}.
   info()                 Carpeta y lista de archivos con su tamaño.
   remove(name)           Solo copias de rescate («rescate-*.tm») y solo cuando lo pide el usuario.

 Por qué F_FULLFSYNC: según la página de manual de fsync(2) de Apple, fsync pasa los datos al dispositivo, pero
 el dispositivo puede no haberlos escrito aún de forma permanente; F_FULLFSYNC pide que los vacíe. Cada operación
 que escribe se protege además con una tarea en segundo plano de iOS, para que no se quede a medias si la app
 pasa a segundo plano.

 Application Support entra en la copia de seguridad del iPhone (iCloud o el ordenador). Los archivos usan la
 protección por defecto de iOS (accesibles tras el primer desbloqueo): antes del primer desbloqueo tras reiniciar
 no se pueden leer, y la app lo trata como «no se puede leer ahora», no como datos dañados.
*/
final class TraceStoreFiles {
    static let shared = TraceStoreFiles()
    let queue = DispatchQueue(label: "com.tracemapapp.store")
    private let maxRead = 4 * 1024 * 1024
    /* Cómo se forzó la última escritura: "F_FULLFSYNC" o "fsync" (para comprobarlo en las pruebas) */
    private(set) var ultimoForzado = ""
    /// Milisegundos de la última llamada para forzar al disco (para medir F_FULLFSYNC en el iPhone de pruebas)
    private(set) var ultimoForzadoMs = 0.0
    let dir: URL

    init(dir: URL? = nil) {
        if let d = dir { self.dir = d } else {
            let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            self.dir = base.appendingPathComponent("TraceMap", isDirectory: true)
        }
        try? FileManager.default.createDirectory(at: self.dir, withIntermediateDirectories: true)
    }

    struct StoreError: Error, CustomStringConvertible {
        let description: String
        init(_ d: String) { description = d }
    }

    private func sistema() -> String { String(cString: strerror(errno)) }

    func url(_ name: String) throws -> URL {
        let ok = name.count >= 1 && name.count <= 64 && !name.hasPrefix(".")
            && name.unicodeScalars.allSatisfy { ($0.isASCII && CharacterSet.alphanumerics.contains($0)) || $0 == "." || $0 == "-" || $0 == "_" }
        guard ok, !name.hasSuffix(".tmp") else { throw StoreError("nombre no válido") }
        return dir.appendingPathComponent(name)
    }

    private func fileSize(_ u: URL) -> Int {
        let n = (try? FileManager.default.attributesOfItem(atPath: u.path))?[.size] as? NSNumber
        return n?.intValue ?? -1
    }

    /* Fuerza los datos de un descriptor al almacenamiento permanente */
    @discardableResult
    func forzar(_ fd: Int32) throws -> String {
        let t0 = DispatchTime.now().uptimeNanoseconds
        defer { ultimoForzadoMs = Double(DispatchTime.now().uptimeNanoseconds - t0) / 1_000_000 }
        if fcntl(fd, F_FULLFSYNC) != -1 { ultimoForzado = "F_FULLFSYNC"; return ultimoForzado }
        if fsync(fd) == 0 { ultimoForzado = "fsync"; return ultimoForzado }
        throw StoreError("no se ha podido forzar la escritura al disco (\(sistema()))")
    }

    private func forzarCarpeta() throws {
        let fd = open(dir.path, O_RDONLY)
        guard fd >= 0 else { throw StoreError("no se puede abrir la carpeta (\(sistema()))") }
        defer { close(fd) }
        try forzar(fd)
    }

    private func appendBytes(_ data: Data, to u: URL, sync: Bool) throws {
        if !FileManager.default.fileExists(atPath: u.path) {
            guard FileManager.default.createFile(atPath: u.path, contents: nil) else { throw StoreError("no se puede crear el archivo (\(sistema()))") }
        }
        let h = try FileHandle(forWritingTo: u)
        defer { try? h.close() }
        try h.seekToEnd()
        try h.write(contentsOf: data)
        if sync { try forzar(h.fileDescriptor) }
    }

    func put(_ name: String, _ text: String, _ mode: String) throws -> Int {
        let final = try url(name)
        let tmp = final.appendingPathExtension("tmp")
        let data = Data(text.utf8)
        switch mode {
        case "all", "begin":
            guard FileManager.default.createFile(atPath: tmp.path, contents: nil) else { throw StoreError("no se puede crear el temporal (\(sistema()))") }
            try appendBytes(data, to: tmp, sync: mode == "all")
        case "more", "commit":
            guard FileManager.default.fileExists(atPath: tmp.path) else { throw StoreError("falta el temporal") }
            try appendBytes(data, to: tmp, sync: mode == "commit")
        default:
            throw StoreError("modo no válido")
        }
        if mode == "all" || mode == "commit" {
            guard rename(tmp.path, final.path) == 0 else { throw StoreError("no se ha podido sustituir el archivo (\(sistema()))") }
            try forzarCarpeta()
            return fileSize(final)
        }
        return -1
    }

    func append(_ name: String, _ text: String) throws -> Int {
        let u = try url(name)
        try appendBytes(Data(text.utf8), to: u, sync: true)
        return fileSize(u)
    }

    func get(_ name: String, _ offset: Int) throws -> [String: Any] {
        let u = try url(name)
        guard FileManager.default.fileExists(atPath: u.path) else { return ["exists": false] }
        let h = try FileHandle(forReadingFrom: u)
        defer { try? h.close() }
        let size = Int(try h.seekToEnd())
        guard offset >= 0, offset <= size else { throw StoreError("posición no válida") }
        try h.seek(toOffset: UInt64(offset))
        var chunk = try h.read(upToCount: maxRead) ?? Data()
        var end = offset + chunk.count
        if end < size {
            // no cortar un carácter UTF-8 por la mitad: se retrocede (como mucho 3 bytes) hasta el inicio del último carácter
            var cut = chunk.count
            while cut > 0 && (chunk[chunk.startIndex + cut - 1] & 0xC0) == 0x80 && chunk.count - cut < 3 { cut -= 1 }
            if cut > 0 {
                let lead = chunk[chunk.startIndex + cut - 1]
                let need = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1
                if chunk.count - (cut - 1) < need { cut -= 1 } else { cut = chunk.count }
            } else { cut = chunk.count }
            chunk = chunk.prefix(cut)
            end = offset + chunk.count
        }
        // lectura tolerante: los bytes no válidos se convierten en U+FFFD, sin fallar
        let s = String(decoding: chunk, as: UTF8.self)
        return ["exists": true, "data": s, "next": end >= size ? -1 : end, "size": size]
    }

    func remove(_ name: String) throws {
        let u = try url(name)
        guard name.hasPrefix("rescate-"), name.hasSuffix(".tm") else { throw StoreError("solo se pueden borrar copias de rescate") }
        guard FileManager.default.fileExists(atPath: u.path) else { return }
        try FileManager.default.removeItem(at: u)
        try forzarCarpeta()
    }

    func info() -> [String: Any] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? []
        let files: [[String: Any]] = names.sorted().map { n in ["name": n, "size": fileSize(dir.appendingPathComponent(n))] }
        return ["dir": dir.path, "files": files]
    }
}

#if canImport(UIKit) && canImport(Capacitor)
/* Tarea en segundo plano de iOS: si la app pasa a segundo plano mientras escribe, iOS le deja terminar */
@MainActor final class TraceStoreTareaFondo {
    private var id: UIBackgroundTaskIdentifier = .invalid
    func empezar() {
        id = UIApplication.shared.beginBackgroundTask(withName: "TraceStore") { [weak self] in
            Task { @MainActor in self?.terminar() }
        }
    }
    func terminar() {
        if id != .invalid { UIApplication.shared.endBackgroundTask(id); id = .invalid }
    }
}
#endif

#if canImport(Capacitor)
public class TraceStorePlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "TraceStorePlugin"
    public let jsName = "TraceStore"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "put", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "append", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "get", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "info", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "remove", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "morir", returnType: CAPPluginReturnPromise)
    ]

    private func run(_ call: CAPPluginCall, _ work: @escaping () throws -> [String: Any]) {
        #if canImport(UIKit)
        Task { @MainActor in
            let tarea = TraceStoreTareaFondo()
            tarea.empezar()
            TraceStoreFiles.shared.queue.async {
                do { call.resolve(try work()) } catch { call.reject("\(error)") }
                Task { @MainActor in tarea.terminar() }
            }
        }
        #else
        TraceStoreFiles.shared.queue.async {
            do { call.resolve(try work()) } catch { call.reject("\(error)") }
        }
        #endif
    }

    @objc func put(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", data = call.getString("data") ?? "", mode = call.getString("mode") ?? "all"
        run(call) { ["size": try TraceStoreFiles.shared.put(name, data, mode), "forzado": TraceStoreFiles.shared.ultimoForzado, "ms": TraceStoreFiles.shared.ultimoForzadoMs] }
    }

    @objc func append(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", data = call.getString("data") ?? ""
        run(call) { ["size": try TraceStoreFiles.shared.append(name, data), "forzado": TraceStoreFiles.shared.ultimoForzado, "ms": TraceStoreFiles.shared.ultimoForzadoMs] }
    }

    @objc func get(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", offset = call.getInt("offset") ?? 0
        run(call) { try TraceStoreFiles.shared.get(name, offset) }
    }

    @objc func info(_ call: CAPPluginCall) {
        run(call) { TraceStoreFiles.shared.info() }
    }

    @objc func remove(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? ""
        run(call) { try TraceStoreFiles.shared.remove(name); return [:] }
    }

    /// SOLO en la compilación de pruebas (identificador que termina en «.pruebas»): mata la app al instante, como cuando
    /// iOS la cierra de golpe, para probar cortes en un punto exacto del guardado. En la app normal no hace nada.
    @objc func morir(_ call: CAPPluginCall) {
        guard (Bundle.main.bundleIdentifier ?? "").hasSuffix(".pruebas") else { call.reject("solo en la compilación de pruebas"); return }
        TraceStoreFiles.shared.queue.async { kill(getpid(), SIGKILL) }
    }
}
#endif
