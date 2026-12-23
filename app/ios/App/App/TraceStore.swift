import Foundation
import Capacitor

/*
 Almacén de Trace Map (etapa 2 del plan de protección de datos).

 Guarda archivos de texto propios de la app en Application Support/TraceMap. No borra nada: solo escribe,
 añade al final y lee. Toda la lógica de copias A/B, diario y comprobaciones está en lib/almacen.js; este
 archivo solo ofrece operaciones de archivo seguras:

   put(name, data, mode)  mode = "all" | "begin" | "more" | "commit"
                          Escribe en <name>.tmp. Con "all" o "commit" fuerza la escritura al disco (fsync)
                          y sustituye <name> de golpe con rename(2), que es atómico: o queda el archivo
                          anterior entero o el nuevo entero, nunca uno a medias.
   append(name, data)     Añade al final de <name> y fuerza la escritura al disco (para el diario).
   get(name, offset)      Lee hasta 4 MB desde offset, cortando en un límite de carácter UTF-8.
                          Devuelve {exists, data, next (-1 si ha terminado), size}.
   info()                 Carpeta y lista de archivos con su tamaño.

 Application Support entra en la copia de seguridad del iPhone (iCloud o el ordenador), así que los datos
 pasan a un iPhone nuevo al restaurar una copia. Los archivos usan la protección por defecto de iOS
 (accesibles tras el primer desbloqueo), para que se pueda guardar con el móvil bloqueado.
*/
final class TraceStoreFiles {
    static let shared = TraceStoreFiles()
    let queue = DispatchQueue(label: "com.tracemapapp.store")
    private let maxRead = 4 * 1024 * 1024

    lazy var dir: URL = {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let d = base.appendingPathComponent("TraceMap", isDirectory: true)
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }()

    struct StoreError: Error, CustomStringConvertible {
        let description: String
        init(_ d: String) { description = d }
    }

    func url(_ name: String) throws -> URL {
        let ok = name.count >= 1 && name.count <= 64 && !name.hasPrefix(".")
            && name.unicodeScalars.allSatisfy { CharacterSet.alphanumerics.contains($0) || $0 == "." || $0 == "-" || $0 == "_" }
        guard ok, !name.hasSuffix(".tmp") else { throw StoreError("nombre no válido") }
        return dir.appendingPathComponent(name)
    }

    private func appendBytes(_ data: Data, to u: URL, sync: Bool) throws {
        if !FileManager.default.fileExists(atPath: u.path) {
            guard FileManager.default.createFile(atPath: u.path, contents: nil) else { throw StoreError("no se puede crear el archivo") }
        }
        let h = try FileHandle(forWritingTo: u)
        defer { try? h.close() }
        try h.seekToEnd()
        try h.write(contentsOf: data)
        if sync { try h.synchronize() }
    }

    private func fileSize(_ u: URL) -> Int {
        let n = (try? FileManager.default.attributesOfItem(atPath: u.path))?[.size] as? NSNumber
        return n?.intValue ?? -1
    }

    private func syncDir() {
        let fd = open(dir.path, O_RDONLY)
        if fd >= 0 { fsync(fd); close(fd) }
    }

    func put(_ name: String, _ text: String, _ mode: String) throws -> Int {
        let final = try url(name)
        let tmp = final.appendingPathExtension("tmp")
        let data = Data(text.utf8)
        switch mode {
        case "all", "begin":
            guard FileManager.default.createFile(atPath: tmp.path, contents: nil) else { throw StoreError("no se puede crear el temporal") }
            try appendBytes(data, to: tmp, sync: mode == "all")
        case "more", "commit":
            guard FileManager.default.fileExists(atPath: tmp.path) else { throw StoreError("falta el temporal") }
            try appendBytes(data, to: tmp, sync: mode == "commit")
        default:
            throw StoreError("modo no válido")
        }
        if mode == "all" || mode == "commit" {
            guard rename(tmp.path, final.path) == 0 else { throw StoreError("no se ha podido sustituir el archivo (\(errno))") }
            syncDir()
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
            // no cortar un carácter UTF-8 por la mitad: se retrocede hasta el inicio del último carácter
            var cut = chunk.count
            while cut > 0 && (chunk[chunk.startIndex + cut - 1] & 0xC0) == 0x80 { cut -= 1 }
            if cut > 0 {
                let lead = chunk[chunk.startIndex + cut - 1]
                let need = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1
                if chunk.count - (cut - 1) < need { cut -= 1 } else { cut = chunk.count }
            }
            chunk = chunk.prefix(cut)
            end = offset + chunk.count
        }
        guard let s = String(data: chunk, encoding: .utf8) else { throw StoreError("el archivo no es texto UTF-8 válido") }
        return ["exists": true, "data": s, "next": end >= size ? -1 : end, "size": size]
    }

    func info() -> [String: Any] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? []
        let files: [[String: Any]] = names.sorted().map { n in ["name": n, "size": fileSize(dir.appendingPathComponent(n))] }
        return ["dir": dir.path, "files": files]
    }
}

public class TraceStorePlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "TraceStorePlugin"
    public let jsName = "TraceStore"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "put", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "append", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "get", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "info", returnType: CAPPluginReturnPromise)
    ]

    private func run(_ call: CAPPluginCall, _ work: @escaping () throws -> [String: Any]) {
        TraceStoreFiles.shared.queue.async {
            do { call.resolve(try work()) } catch { call.reject("\(error)") }
        }
    }

    @objc func put(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", data = call.getString("data") ?? "", mode = call.getString("mode") ?? "all"
        run(call) { ["size": try TraceStoreFiles.shared.put(name, data, mode)] }
    }

    @objc func append(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", data = call.getString("data") ?? ""
        run(call) { ["size": try TraceStoreFiles.shared.append(name, data)] }
    }

    @objc func get(_ call: CAPPluginCall) {
        let name = call.getString("name") ?? "", offset = call.getInt("offset") ?? 0
        run(call) { try TraceStoreFiles.shared.get(name, offset) }
    }

    @objc func info(_ call: CAPPluginCall) {
        run(call) { TraceStoreFiles.shared.info() }
    }
}
