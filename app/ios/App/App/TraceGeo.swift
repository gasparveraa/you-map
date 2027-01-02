import Foundation
import CoreLocation
import UIKit
import Capacitor
import UserNotifications

/*
 GPS de Trace Map que gasta poca batería.

 - Si te mueves: GPS con precisión de unos 10 m. Se guarda una posición cada 30 m andando
   (cada 120 m en coche o tren). Los hexágonos miden unos 170 m de lado, así que no hace falta más.
 - El iPhone NO filtra por distancia (distanceFilter): desde iOS 16.4, con ese filtro y los avisos de cambio grande de
   sitio a la vez, iOS duerme la app en segundo plano y el camino sale a trozos. El filtro se hace aquí (tocaGuardar).
   https://developer.apple.com/forums/thread/726945
 - Si llevas 3 minutos sin moverte: pasa a vigilar con precisión de 100 m (sobre todo wifi y antenas), sin dormirse del todo.
   Vuelve al GPS con el primer aviso de que te has movido, venga de donde venga: esa vigilancia, un círculo de 150 m
   o el aviso de iOS de cambio grande de sitio. Un aviso poco preciso también vale para despertar, pero no se pinta.
 - Con el modo ahorro de energía del iPhone, las posiciones se piden más espaciadas, pero igual de precisas.
 - Las posiciones se guardan aquí, en el móvil, aunque la web de dentro de la app esté dormida
   o la app cerrada. Al abrir la app, la web las recoge todas y pinta los hexágonos.

 Modos:
 - "paint": pinta hexágonos por donde vas (también con la app cerrada), con todo lo de arriba.
 - "places": NO pinta hexágonos, pero desbloquea lugares y países. No usa el GPS: el iPhone vigila,
   con las antenas de móvil y wifi, círculos invisibles alrededor de los 19 lugares más cercanos
   (el máximo que deja iOS son 20) y avisa al entrar. Al moverte unos cientos de metros,
   se cambian por los 19 más cercanos a donde estés. Gasta muchísimo menos.
 - "off": nada.
*/
final class TraceGeo: NSObject, CLLocationManagerDelegate {
    static let shared = TraceGeo()

    private let lm = CLLocationManager()
    private let defaults = UserDefaults.standard
    private(set) var mode: String
    private var updating = false
    private var still = false
    private var fast = false
    private var anchor: CLLocation?
    private var guardado: CLLocation?       // último punto guardado
    private var enFondo = false             // las posiciones se pidieron con la app en segundo plano
    private var recibidas = 0, pulso = Date()
    private var anchorTime = Date()
    private var stillTimer: Timer?
    private let lista: TraceGeoLista
    private let stillRegionId = "tracegeo.still"
    private let placePrefix = "tracegeo.p."
    private var places: [(la: Double, ln: Double, r: Double, id: String)] = []

    var onPoints: (() -> Void)?
    var onAuth: ((String) -> Void)?

    private static var carpeta: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    private override init() {
        let m = UserDefaults.standard.string(forKey: "tracegeo.mode") ?? "off"
        mode = (m == "always" || m == "open") ? "paint" : m
        lista = TraceGeoLista(url: TraceGeo.carpeta.appendingPathComponent("tracegeo-lista.txt"))
        super.init()
        lm.delegate = self
        lm.activityType = .other
        lm.pausesLocationUpdatesAutomatically = false
        loadPlaces()
        NotificationCenter.default.addObserver(self, selector: #selector(powerChanged), name: .NSProcessInfoPowerStateDidChange, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(enPantalla), name: UIApplication.didBecomeActiveNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(unlocked), name: UIApplication.protectedDataDidBecomeAvailableNotification, object: nil)
    }

    // Si iOS abrió la app antes del primer desbloqueo tras encender el iPhone, los ajustes no se podían leer
    // y el GPS quedó apagado: al desbloquear se vuelven a leer y se sigue donde se quedó
    @objc private func unlocked() {
        if places.isEmpty { loadPlaces() }
        guard mode == "off", let m = defaults.string(forKey: "tracegeo.mode"), m != "off" else { return }
        TraceGeoRegistro.shared.apunta("GPS: se recupera tras el primer desbloqueo")
        start(mode: m)
    }

    // iOS solo mantiene sin cortes las posiciones pedidas con la app en pantalla: si se pidieron en segundo plano, se piden otra vez
    @objc private func enPantalla() {
        guard enFondo, updating, mode == "paint" else { return }
        lm.stopUpdatingLocation()
        enciende()
    }

    private func enciende() {
        enFondo = UIApplication.shared.applicationState != .active
        // Si la app la ha despertado iOS, sin este indicador las posiciones se cortan a los pocos segundos. Se quita al abrir la app
        lm.showsBackgroundLocationIndicator = enFondo
        lm.startUpdatingLocation(); updating = true
    }

    // Al arrancar la app (también cuando iOS la despierta en segundo plano) se sigue donde se quedó
    func resume() {
        TraceGeoRegistro.shared.apunta("GPS: modo \(mode), permiso \(authString())")
        if mode != "off" { start(mode: mode) }
    }

    func start(mode m0: String) {
        let m = (m0 == "always" || m0 == "open") ? "paint" : m0
        mode = m
        defaults.set(m, forKey: "tracegeo.mode")
        if m == "off" { stop(); return }
        let st = lm.authorizationStatus
        if st == .notDetermined {
            lm.requestWhenInUseAuthorization()
            return
        }
        if st == .authorizedWhenInUse && !defaults.bool(forKey: "tracegeo.askedAlways") {
            defaults.set(true, forKey: "tracegeo.askedAlways")
            lm.requestAlwaysAuthorization()
        }
        guard st == .authorizedAlways || st == .authorizedWhenInUse else {
            onAuth?(authString())
            return
        }
        if st == .authorizedAlways {
            // Despierta la app cuando te mueves bastante, aunque esté cerrada
            lm.startMonitoringSignificantLocationChanges()
        } else {
            lm.stopMonitoringSignificantLocationChanges()
        }
        if m == "places" {
            lm.showsBackgroundLocationIndicator = false
            // Sin GPS: solo antenas (cambios grandes de sitio y círculos alrededor de los lugares)
            stillTimer?.invalidate(); stillTimer = nil
            for r in lm.monitoredRegions where r.identifier == stillRegionId { lm.stopMonitoring(for: r) }
            still = false
            if st == .authorizedAlways {
                lm.allowsBackgroundLocationUpdates = false
                lm.stopUpdatingLocation(); updating = false
                lm.desiredAccuracy = kCLLocationAccuracyHundredMeters
                lm.requestLocation()
            } else {
                // Sin permiso «Siempre» solo funciona con la app abierta: GPS suave mientras se ve
                lm.allowsBackgroundLocationUpdates = false
                lm.desiredAccuracy = kCLLocationAccuracyHundredMeters
                lm.distanceFilter = 100
                if !updating { lm.startUpdatingLocation(); updating = true }
            }
            refreshPlaceRegions(around: lm.location)
            return
        }
        clearPlaceRegions()
        lm.allowsBackgroundLocationUpdates = true
        goMoving()
    }

    // MARK: - Círculos alrededor de los lugares (modo "places")

    func setPlaces(_ list: [[Any]]) {
        places = list.compactMap { a in
            guard a.count >= 4, let la = (a[0] as? NSNumber)?.doubleValue, let ln = (a[1] as? NSNumber)?.doubleValue,
                  let r = (a[2] as? NSNumber)?.doubleValue, let id = a[3] as? String else { return nil }
            return (la, ln, r, id)
        }
        if let d = try? JSONSerialization.data(withJSONObject: places.map { [$0.la, $0.ln, $0.r, $0.id] }) {
            try? d.write(to: placesURL, options: .atomic)
        }
        if mode == "places" { refreshPlaceRegions(around: lm.location) }
    }

    private var placesURL: URL { TraceGeo.carpeta.appendingPathComponent("tracegeo-places.json") }

    private func loadPlaces() {
        guard let d = try? Data(contentsOf: placesURL), let a = try? JSONSerialization.jsonObject(with: d) as? [[Any]] else { return }
        places = a.compactMap { x in
            guard x.count >= 4, let la = (x[0] as? NSNumber)?.doubleValue, let ln = (x[1] as? NSNumber)?.doubleValue,
                  let r = (x[2] as? NSNumber)?.doubleValue, let id = x[3] as? String else { return nil }
            return (la, ln, r, id)
        }
    }

    private func clearPlaceRegions() {
        for r in lm.monitoredRegions where r.identifier.hasPrefix(placePrefix) { lm.stopMonitoring(for: r) }
    }

    private func refreshPlaceRegions(around loc: CLLocation?) {
        guard mode == "places", let loc = loc, !places.isEmpty, CLLocationManager.isMonitoringAvailable(for: CLCircularRegion.self) else { return }
        let la0 = loc.coordinate.latitude, ln0 = loc.coordinate.longitude, k = cos(la0 * .pi / 180)
        let near = places.map { p -> (Double, Int) in
            let dy = p.la - la0, dx = (p.ln - ln0) * k
            return (dy * dy + dx * dx, 0)
        }.enumerated().sorted { $0.element.0 < $1.element.0 }.prefix(19).map { places[$0.offset] }
        clearPlaceRegions()
        let maxR = lm.maximumRegionMonitoringDistance
        for p in near {
            let r = CLCircularRegion(center: CLLocationCoordinate2D(latitude: p.la, longitude: p.ln), radius: min(max(p.r, 150), maxR), identifier: placePrefix + p.id)
            r.notifyOnEntry = true
            r.notifyOnExit = false
            lm.startMonitoring(for: r)
        }
    }

    func locationManager(_ manager: CLLocationManager, didEnterRegion region: CLRegion) {
        guard region.identifier.hasPrefix(placePrefix), let c = region as? CLCircularRegion else { return }
        let id = String(region.identifier.dropFirst(placePrefix.count))
        places.removeAll { $0.id == id }
        lm.stopMonitoring(for: region)
        lista.add([["la": c.center.latitude, "ln": c.center.longitude, "ac": 30, "np": 1, "t": Date().timeIntervalSince1970 * 1000]], fijo: true)
        onPoints?()
    }

    func locationManager(_ manager: CLLocationManager, didDetermineState state: CLRegionState, for region: CLRegion) {
        // Si al empezar a vigilar ya estás dentro del círculo de un lugar, también cuenta
        if state == .inside && region.identifier.hasPrefix(placePrefix) {
            locationManager(manager, didEnterRegion: region)
        }
    }

    func stop() {
        TraceGeoRegistro.shared.apunta("GPS: apagado desde la app")
        mode = "off"
        defaults.set("off", forKey: "tracegeo.mode")
        stillTimer?.invalidate(); stillTimer = nil
        lm.stopUpdatingLocation(); updating = false
        lm.stopMonitoringSignificantLocationChanges()
        for r in lm.monitoredRegions where r.identifier == stillRegionId { lm.stopMonitoring(for: r) }
        clearPlaceRegions()
        still = false
    }

    func authString() -> String {
        switch lm.authorizationStatus {
        case .authorizedAlways: return "always"
        case .authorizedWhenInUse: return "inuse"
        case .denied, .restricted: return "denied"
        default: return "ask"
        }
    }

    var isStill: Bool { still }

    // Entrega posiciones sin borrarlas; ack las borra cuando la web ya ha guardado el progreso (ver TraceGeoLista)
    func take(b: String, after: Int, max: Int) -> [String: Any]? { lista.take(b: b, after: after, max: max) }
    func ack(b: String, n: Int) { lista.ack(b: b, n: n) }
    var pending: Int { lista.pendientes }
    var unsaved: Bool { lista.sinGuardar }

    // MARK: - Moverse y estar quieto

    private func goMoving() {
        let vigilaba = still
        still = false
        for r in lm.monitoredRegions where r.identifier == stillRegionId { lm.stopMonitoring(for: r) }
        applyAccuracy()
        if !updating { enciende(); TraceGeoRegistro.shared.apunta("GPS ENCENDIDO") }
        else if vigilaba { TraceGeoRegistro.shared.apunta("GPS a toda precisión") }
        anchorTime = Date()
        scheduleStillCheck()
    }

    private func goStill(at loc: CLLocation) {
        // Solo con permiso "Siempre": la vigilancia del círculo necesita ese permiso para despertar la app
        guard mode == "paint", lm.authorizationStatus == .authorizedAlways else { return }
        still = true
        fast = false
        anchor = loc
        stillTimer?.invalidate(); stillTimer = nil
        // No se para del todo: si se parase, iOS dormiría la app y todo dependería de que avisara a tiempo
        applyAccuracy()
        TraceGeoRegistro.shared.apunta("GPS EN REPOSO: 3 minutos quieto; vigila con poca precisión y un círculo de 150 m")
        let region = CLCircularRegion(center: loc.coordinate, radius: 150, identifier: stillRegionId)
        region.notifyOnExit = true
        region.notifyOnEntry = false
        lm.startMonitoring(for: region)
    }

    private func scheduleStillCheck() {
        stillTimer?.invalidate()
        stillTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in
            guard let self = self, !self.still, self.mode == "paint" else { return }
            if Date().timeIntervalSince(self.anchorTime) >= 180, let loc = self.anchor ?? self.lm.location {
                self.goStill(at: loc)
            }
        }
    }

    private func applyAccuracy() {
        // Nunca menos de 100 m de precisión ni con filtro de distancia: iOS dormiría la app (ver arriba)
        lm.distanceFilter = kCLDistanceFilterNone
        lm.desiredAccuracy = still ? kCLLocationAccuracyHundredMeters : kCLLocationAccuracyNearestTenMeters
    }

    // Guarda un punto solo si te has alejado bastante del anterior. Cuanto peor es la señal, más lejos tiene que estar
    private func tocaGuardar(_ loc: CLLocation) -> Bool {
        guard let g = guardado else { return true }
        let low = ProcessInfo.processInfo.isLowPowerModeEnabled
        let paso: Double = fast ? (low ? 250 : 120) : (low ? 60 : 30)
        return loc.distance(from: g) >= max(paso, loc.horizontalAccuracy)
    }

    @objc private func powerChanged() {
        DispatchQueue.main.async { TraceGeoRegistro.shared.apunta("ahorro de energía: \(ProcessInfo.processInfo.isLowPowerModeEnabled ? "sí" : "no")") }
        DispatchQueue.main.async { if self.updating { self.applyAccuracy() } }
    }

    // MARK: - CLLocationManagerDelegate

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        if mode == "places" {
            guard let loc = locations.last, loc.horizontalAccuracy >= 0 else { return }
            if loc.horizontalAccuracy <= 1500 {
                lista.add([["la": loc.coordinate.latitude, "ln": loc.coordinate.longitude, "ac": loc.horizontalAccuracy, "np": 1, "t": loc.timestamp.timeIntervalSince1970 * 1000]])
                onPoints?()
            }
            refreshPlaceRegions(around: loc)
            return
        }
        recibidas += locations.count
        if Date().timeIntervalSince(pulso) >= 600 {
            TraceGeoRegistro.shared.apunta("sigue despierta: \(recibidas) posiciones del iPhone en \(Int(Date().timeIntervalSince(pulso) / 60)) min\(still ? ", en reposo" : "")")
            pulso = Date(); recibidas = 0
        }
        var added: [[String: Any]] = []
        for loc in locations {
            let acc = loc.horizontalAccuracy
            guard acc >= 0 else { continue }
            if still {
                // En reposo cualquier posición sirve para saber si te has movido, aunque no sea precisa
                guard mode != "off", abs(loc.timestamp.timeIntervalSinceNow) < 120, let a = anchor else { continue }
                let d = loc.distance(from: a)
                guard d > max(100, min(acc, 500)) else { continue }
                TraceGeoRegistro.shared.apunta("te has movido (precisión \(Int(acc)) m)")
                goMoving()
            }
            guard acc <= 100 else { continue }
            let jitter = max(50, acc)
            if let a = anchor, loc.distance(from: a) < jitter {
                // quieto: el GPS baila unos metros, no cuenta como moverse
            } else {
                anchor = loc
                anchorTime = Date()
            }
            let kmh = loc.speed >= 0 ? loc.speed * 3.6 : -1
            let nowFast = kmh > 30
            fast = nowFast
            guard tocaGuardar(loc) else { continue }
            guardado = loc
            var p: [String: Any] = [
                "la": loc.coordinate.latitude,
                "ln": loc.coordinate.longitude,
                "ac": acc,
                "t": loc.timestamp.timeIntervalSince1970 * 1000
            ]
            if loc.verticalAccuracy >= 0 { p["al"] = loc.altitude }
            if loc.speed >= 0 { p["sp"] = loc.speed }
            added.append(p)
        }
        if !added.isEmpty {
            lista.add(added)
            TraceGeoRegistro.shared.llegan(added.count, precision: added.compactMap { $0["ac"] as? Double }.max() ?? 0)
            onPoints?()
        }
    }

    func locationManager(_ manager: CLLocationManager, didExitRegion region: CLRegion) {
        if region.identifier == stillRegionId && mode != "off" {
            TraceGeoRegistro.shared.apunta("sales del círculo de 150 m")
            goMoving()
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        onAuth?(authString())
        let st = manager.authorizationStatus
        TraceGeoRegistro.shared.apunta("permiso: \(authString()), ubicación \(manager.accuracyAuthorization == .fullAccuracy ? "precisa" : "aproximada")")
        if mode != "off" && (st == .authorizedAlways || st == .authorizedWhenInUse) {
            start(mode: mode)
        }
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        // Sin señal un momento (túnel, interior): se sigue intentando
        TraceGeoRegistro.shared.apunta("aviso del GPS: código \((error as NSError).code)")
    }
}

/*
 Aviso al cerrar la app del todo (deslizarla hacia arriba). iOS deja de guardar el camino y el usuario no se entera:
 en ese momento se deja puesta una notificación del propio móvil. Solo si la persona lo ha pedido y se están pintando hexágonos.
 iOS avisa del cierre si la app está despierta, que es lo normal mientras pinta; si la tenía dormida, no hay aviso.
*/
final class TraceAviso {
    static let shared = TraceAviso()
    private let id = "tracemap.cerrada", clave = "tracegeo.aviso"
    private var puesto = false

    func arranca() {
        guard !puesto else { return }
        puesto = true
        NotificationCenter.default.addObserver(forName: UIApplication.willTerminateNotification, object: nil, queue: nil) { [weak self] _ in self?.alCerrar() }
        NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: nil) { [weak self] _ in self?.quitar() }
        // Si iOS la ha vuelto a abrir sola y ya está guardando, el aviso sobra
        if TraceGeo.shared.mode == "paint" { quitar() }
    }

    func poner(_ on: Bool, _ fin: @escaping (Bool) -> Void) {
        guard on else { UserDefaults.standard.set(false, forKey: clave); quitar(); fin(false); return }
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { ok, _ in
            DispatchQueue.main.async { UserDefaults.standard.set(ok, forKey: self.clave); fin(ok) }
        }
    }

    private func quitar() {
        let c = UNUserNotificationCenter.current()
        c.removePendingNotificationRequests(withIdentifiers: [id])
        c.removeDeliveredNotifications(withIdentifiers: [id])
    }

    private func alCerrar() {
        guard UserDefaults.standard.bool(forKey: clave), TraceGeo.shared.mode == "paint" else { return }
        let m = UNMutableNotificationContent()
        m.title = "Trace Map ha dejado de guardar tu camino"
        m.body = "Toca aquí para seguir. No hace falta cerrarla: basta con bloquear el móvil."
        m.sound = .default
        let hecho = DispatchSemaphore(value: 0)
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: id, content: m, trigger: UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false))) { _ in hecho.signal() }
        _ = hecho.wait(timeout: .now() + 2)   // iOS da unos segundos antes de cerrar: se espera a que quede puesta
        TraceGeoRegistro.shared.apunta("aviso de cierre puesto")
    }
}

/* Puente para que la web de dentro de la app hable con el GPS */
@objc(TraceGeoPlugin)
public class TraceGeoPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "TraceGeoPlugin"
    public let jsName = "TraceGeo"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "start", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "take", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "ack", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "registro", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "registroBorrar", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "status", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "openSettings", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "avisoPoner", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setPlaces", returnType: CAPPluginReturnPromise)
    ]

    public override func load() {
        TraceGeo.shared.onPoints = { [weak self] in
            self?.notifyListeners("points", data: [:])
        }
        TraceGeo.shared.onAuth = { [weak self] s in
            self?.notifyListeners("auth", data: ["status": s])
        }
    }

    @objc func start(_ call: CAPPluginCall) {
        let mode = call.getString("mode") ?? "paint"
        DispatchQueue.main.async {
            TraceGeo.shared.start(mode: mode)
            call.resolve(["auth": TraceGeo.shared.authString()])
        }
    }

    @objc func stop(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            TraceGeo.shared.stop()
            call.resolve()
        }
    }

    @objc func take(_ call: CAPPluginCall) {
        let b = call.getString("b") ?? "", after = Int(call.getDouble("after") ?? 0), max = call.getInt("max") ?? 400
        DispatchQueue.main.async {
            if let r = TraceGeo.shared.take(b: b, after: after, max: max) { call.resolve(r) } else { call.reject("ahora no se puede leer la lista") }
        }
    }

    @objc func ack(_ call: CAPPluginCall) {
        let b = call.getString("b") ?? "", n = Int(call.getDouble("n") ?? 0)
        DispatchQueue.main.async {
            TraceGeo.shared.ack(b: b, n: n)
            call.resolve()
        }
    }

    /* Solo en la compilación de pruebas; en la app normal devuelve texto vacío */
    @objc func registro(_ call: CAPPluginCall) {
        DispatchQueue.main.async { call.resolve(["texto": TraceGeoRegistro.shared.leer()]) }
    }

    @objc func registroBorrar(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            TraceGeoRegistro.shared.borrar()
            call.resolve()
        }
    }

    @objc func status(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            call.resolve(["auth": TraceGeo.shared.authString(), "mode": TraceGeo.shared.mode, "still": TraceGeo.shared.isStill,
                          "pending": TraceGeo.shared.pending, "unsaved": TraceGeo.shared.unsaved])
        }
    }

    @objc func setPlaces(_ call: CAPPluginCall) {
        let list = call.getArray("places") ?? []
        let rows = list.compactMap { $0 as? [Any] }
        DispatchQueue.main.async {
            TraceGeo.shared.setPlaces(rows)
            call.resolve()
        }
    }

    @objc func avisoPoner(_ call: CAPPluginCall) {
        let on = call.getBool("on") ?? false
        DispatchQueue.main.async { TraceAviso.shared.poner(on) { ok in call.resolve(["on": ok]) } }
    }

    @objc func openSettings(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if let url = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(url)
            }
            call.resolve()
        }
    }
}

/* Pantalla de Capacitor que registra el GPS y el almacén (TraceStore.swift) de Trace Map */
class TraceBridgeViewController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(TraceGeoPlugin())
        bridge?.registerPluginInstance(TraceStorePlugin())
    }
}
