import Foundation
import UIKit

/*
 Registro de lo que hace el GPS. SOLO en la compilación de pruebas (identificador que termina en «.pruebas»):
 en la app normal no escribe ni guarda nada.

 Apunta cuándo se abre la app, si iOS la ha despertado, cuándo se enciende y se apaga el GPS, el permiso, si el
 móvil está bloqueado y la batería. NO guarda coordenadas ni nombres: solo cuántos puntos llegan.

 Archivo «tracegeo-registro.txt». Se crea sin la protección por desbloqueo, para poder apuntar también lo que pasa
 entre que se enciende el iPhone y se desbloquea por primera vez. Se usa siempre desde el hilo principal.
*/
final class TraceGeoRegistro {
    static let shared = TraceGeoRegistro()

    let activo = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".pruebas")
    private let maximo = 1_000_000
    private var puntos = 0
    private var peorPrecision = 0.0
    private var ultimoPunto: Date?
    private var observadores: [NSObjectProtocol] = []
    private let fecha: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f
    }()

    private var url: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("tracegeo-registro.txt")
    }

    private init() {}

    /* Una vez, al arrancar la app */
    func arranque(porUbicacion: Bool) {
        guard activo else { return }
        UIDevice.current.isBatteryMonitoringEnabled = true
        let min = Int(ProcessInfo.processInfo.systemUptime / 60)
        apunta("ARRANQUE" + (porUbicacion ? " · la ha despertado iOS por la ubicación" : "") + " · iPhone activo unos \(min) min desde que se encendió")
        observa(UIApplication.didBecomeActiveNotification, "app en pantalla")
        observa(UIApplication.didEnterBackgroundNotification, "app en segundo plano")
        observa(UIApplication.willTerminateNotification, "la app se cierra")
        observa(UIApplication.protectedDataWillBecomeUnavailableNotification, "móvil bloqueado")
        observa(UIApplication.protectedDataDidBecomeAvailableNotification, "móvil desbloqueado")
        observa(UIDevice.batteryLevelDidChangeNotification, "cambia la batería")
        observa(UIDevice.batteryStateDidChangeNotification, "cargador puesto o quitado")
    }

    private func observa(_ n: Notification.Name, _ texto: String) {
        observadores.append(NotificationCenter.default.addObserver(forName: n, object: nil, queue: .main) { [weak self] _ in
            self?.apunta(texto)
        })
    }

    /* Han llegado puntos del GPS: se apuntan de diez en diez, y siempre el primero tras un hueco */
    func llegan(_ n: Int, precision: Double) {
        guard activo, n > 0 else { return }
        if let u = ultimoPunto {
            let hueco = Date().timeIntervalSince(u)
            if hueco > 120 { apunta("vuelven los puntos tras \(Int(hueco / 60)) min \(Int(hueco) % 60) s sin ninguno") }
        } else {
            apunta("primer punto desde que arrancó la app")
        }
        ultimoPunto = Date()
        puntos += n
        peorPrecision = max(peorPrecision, precision)
        if puntos >= 10 { volcarPuntos() }
    }

    func apunta(_ texto: String) {
        guard activo else { return }
        volcarPuntos()
        escribe(texto)
    }

    private func volcarPuntos() {
        guard puntos > 0 else { return }
        let t = "\(puntos) puntos (precisión, el peor: \(Int(peorPrecision)) m)"
        puntos = 0
        peorPrecision = 0
        escribe(t)
    }

    private func escribe(_ texto: String) {
        let app = UIApplication.shared
        let pantalla = app.applicationState == .active ? "abierta" : "fondo"
        let bloqueo = app.isProtectedDataAvailable ? "" : ", bloqueado"
        let nivel = UIDevice.current.batteryLevel
        let bat = nivel < 0 ? "?" : "\(Int((nivel * 100).rounded()))%"
        let carga = UIDevice.current.batteryState == .charging || UIDevice.current.batteryState == .full ? "+" : ""
        let linea = "\(fecha.string(from: Date())) | \(bat)\(carga) | \(pantalla)\(bloqueo) | \(texto)\n"
        let u = url
        if !FileManager.default.fileExists(atPath: u.path) {
            FileManager.default.createFile(atPath: u.path, contents: nil, attributes: [.protectionKey: FileProtectionType.none])
        }
        guard let h = try? FileHandle(forWritingTo: u) else { return }
        defer { try? h.close() }
        guard let fin = try? h.seekToEnd() else { return }
        try? h.write(contentsOf: Data(linea.utf8))
        if fin > UInt64(maximo) { recortar(u) }
    }

    /* Con más de 1 MB se queda la mitad más reciente */
    private func recortar(_ u: URL) {
        guard let d = try? Data(contentsOf: u) else { return }
        let texto = String(decoding: d.suffix(maximo / 2), as: UTF8.self)
        let limpio = "(se ha quitado lo más antiguo)\n" + texto.drop { $0 != "\n" }.dropFirst()
        try? Data(limpio.utf8).write(to: u, options: [.atomic, .noFileProtection])
    }

    func leer() -> String {
        guard activo else { return "" }
        volcarPuntos()
        guard let d = try? Data(contentsOf: url) else { return "" }
        return String(decoding: d, as: UTF8.self)
    }

    func borrar() {
        guard activo else { return }
        puntos = 0
        try? FileManager.default.removeItem(at: url)
        apunta("registro borrado: empieza una prueba nueva")
    }
}
