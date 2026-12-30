import Foundation
#if canImport(UIKit)
import UIKit
#endif

/*
 Cuaderno del registro: el archivo de texto y la cuenta de puntos. Sin nada propio del iPhone, para poder probarlo en un Mac.

 Los puntos se apuntan de diez en diez, pero la cuenta total se guarda en un archivo aparte en cuanto llega cada uno.
 Si la app se cierra de golpe, al volver se compara esa cuenta con la última apuntada y se escribe lo que faltaba.
*/
final class TraceGeoCuaderno {
    let url: URL
    let urlCuenta: URL
    private let maximo: Int
    private(set) var total = 0
    private var apuntados = 0
    private var peor = 0.0

    init(carpeta: URL, maximo: Int = 1_000_000) {
        self.maximo = maximo
        url = carpeta.appendingPathComponent("tracegeo-registro.txt")
        urlCuenta = carpeta.appendingPathComponent("tracegeo-registro-cuenta.txt")
        try? FileManager.default.createDirectory(at: carpeta, withIntermediateDirectories: true)
        apuntados = TraceGeoCuaderno.ultimoTotal(leer())
        let guardado = (try? Data(contentsOf: urlCuenta)).flatMap { Int(String(decoding: $0, as: UTF8.self)) } ?? 0
        total = max(guardado, apuntados)
    }

    /* Puntos que llegaron y no están en ninguna línea */
    var sinApuntar: Int { total - apuntados }

    func llegan(_ n: Int, precision: Double) {
        total += n
        peor = max(peor, precision)
        try? Data(String(total).utf8).write(to: urlCuenta, options: [.atomic, .noFileProtection])
    }

    /* Texto de los puntos que faltan por apuntar; nil si no hay ninguno. Quien lo pide debe escribirlo */
    func textoPuntos(trasCierre: Bool = false) -> String? {
        let n = sinApuntar
        guard n > 0 else { return nil }
        if trasCierre { return "la app se cerró de golpe con \(n) puntos sin apuntar aquí (total \(total))" }
        return "\(n) puntos (precisión, el peor: \(Int(peor)) m; total \(total))"
    }

    func escribe(_ linea: String) {
        if !FileManager.default.fileExists(atPath: url.path) {
            FileManager.default.createFile(atPath: url.path, contents: nil, attributes: [.protectionKey: FileProtectionType.none])
        }
        guard let h = try? FileHandle(forWritingTo: url) else { return }
        defer { try? h.close() }
        guard let fin = try? h.seekToEnd(), (try? h.write(contentsOf: Data((linea + "\n").utf8))) != nil else { return }
        let t = TraceGeoCuaderno.ultimoTotal(linea)
        if t > 0 { apuntados = t; peor = 0 }
        if fin > UInt64(maximo) { recortar() }
    }

    /* Con más del máximo se queda la mitad más reciente */
    private func recortar() {
        guard let d = try? Data(contentsOf: url) else { return }
        let texto = String(decoding: d.suffix(maximo / 2), as: UTF8.self)
        let limpio = "(se ha quitado lo más antiguo; total \(apuntados))\n" + texto.drop { $0 != "\n" }.dropFirst()
        try? Data(limpio.utf8).write(to: url, options: [.atomic, .noFileProtection])
    }

    func leer() -> String {
        guard let d = try? Data(contentsOf: url) else { return "" }
        return String(decoding: d, as: UTF8.self)
    }

    func borrar() {
        try? FileManager.default.removeItem(at: url)
        try? FileManager.default.removeItem(at: urlCuenta)
        total = 0
        apuntados = 0
        peor = 0
    }

    /* Nanosegundos desde que se encendió el aparato, contando el tiempo dormido.
       No sirve CLOCK_MONOTONIC (cambia cuando el sistema ajusta la hora) ni ProcessInfo.systemUptime (no cuenta el sueño) */
    static func encendidoDesdeHace() -> UInt64 { clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) }

    /* El último «total N)» que haya en el texto */
    static func ultimoTotal(_ texto: String) -> Int {
        guard let r = texto.range(of: "total ", options: .backwards) else { return 0 }
        return Int(texto[r.upperBound...].prefix { $0.isNumber }) ?? 0
    }
}

#if canImport(UIKit)

/*
 Registro de lo que hace el GPS. SOLO en la compilación de pruebas (identificador que termina en «.pruebas») y en las
 versiones de TestFlight (su receta pone TMDiagnostico en Info.plist): en la app de la App Store no escribe ni guarda nada.

 Apunta cuándo se abre la app, si iOS la ha despertado, cuándo se enciende y se apaga el GPS, el permiso, si el
 móvil está bloqueado y la batería. NO guarda coordenadas ni nombres: solo cuántos puntos llegan.

 Archivo «tracegeo-registro.txt». Se crea sin la protección por desbloqueo, para poder apuntar también lo que pasa
 entre que se enciende el iPhone y se desbloquea por primera vez. Se usa siempre desde el hilo principal.
*/
final class TraceGeoRegistro {
    static let shared = TraceGeoRegistro()

    let activo = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".pruebas")
        || (Bundle.main.object(forInfoDictionaryKey: "TMDiagnostico") as? Bool) == true
    private lazy var cuaderno = TraceGeoCuaderno(carpeta: FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0])
    private var ultimoPunto: Date?
    private var observadores: [NSObjectProtocol] = []
    private let fecha: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f
    }()

    private init() {}

    /* Una vez, al arrancar la app */
    func arranque(porUbicacion: Bool) {
        guard activo else { return }
        UIDevice.current.isBatteryMonitoringEnabled = true
        let min = TraceGeoCuaderno.encendidoDesdeHace() / 60_000_000_000
        if let t = cuaderno.textoPuntos(trasCierre: true) { escribe(t) }
        apunta("ARRANQUE" + (porUbicacion ? " · la ha despertado iOS por la ubicación" : "") + " · iPhone encendido hace \(min) min")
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
        cuaderno.llegan(n, precision: precision)
        if cuaderno.sinApuntar >= 10 { volcarPuntos() }
    }

    func apunta(_ texto: String) {
        guard activo else { return }
        volcarPuntos()
        escribe(texto)
    }

    private func volcarPuntos() {
        if let t = cuaderno.textoPuntos() { escribe(t) }
    }

    private func escribe(_ texto: String) {
        let app = UIApplication.shared
        let pantalla = app.applicationState == .active ? "abierta" : "fondo"
        let bloqueo = app.isProtectedDataAvailable ? "" : ", bloqueado"
        let nivel = UIDevice.current.batteryLevel
        let bat = nivel < 0 ? "?" : "\(Int((nivel * 100).rounded()))%"
        let carga = UIDevice.current.batteryState == .charging || UIDevice.current.batteryState == .full ? "+" : ""
        cuaderno.escribe("\(fecha.string(from: Date())) | \(bat)\(carga) | \(pantalla)\(bloqueo) | \(texto)")
    }

    func leer() -> String {
        guard activo else { return "" }
        volcarPuntos()
        return cuaderno.leer()
    }

    func borrar() {
        guard activo else { return }
        cuaderno.borrar()
        apunta("registro borrado: empieza una prueba nueva")
    }
}
#endif
