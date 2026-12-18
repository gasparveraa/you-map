import Foundation
import CoreLocation
import UIKit
import Capacitor

/*
 GPS de Trace Map que gasta poca batería.

 - Si te mueves: GPS con precisión de unos 10 m y una posición cada 30 m andando
   (cada 120 m en coche o tren). Los hexágonos miden unos 170 m de lado, así que no hace falta más.
 - Si llevas 3 minutos sin moverte: el GPS se apaga. El iPhone vigila un círculo de 150 m
   a tu alrededor con las antenas de móvil y wifi (casi no gasta) y, al salir de él, vuelve a encender el GPS.
 - Con el modo ahorro de energía del iPhone, las posiciones se piden aún más espaciadas.
 - Las posiciones se guardan aquí, en el móvil, aunque la web de dentro de la app esté dormida
   o la app cerrada. Al abrir la app, la web las recoge todas y pinta los hexágonos.

 Modos: "always" (también con la app cerrada), "open" (solo con la app abierta) y "off" (no pinta).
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
    private var anchorTime = Date()
    private var stillTimer: Timer?
    private var buffer: [[String: Any]] = []
    private let maxPoints = 30000
    private let stillRegionId = "tracegeo.still"

    var onPoints: (() -> Void)?
    var onAuth: ((String) -> Void)?

    private var fileURL: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("tracegeo-points.json")
    }

    private override init() {
        mode = UserDefaults.standard.string(forKey: "tracegeo.mode") ?? "off"
        super.init()
        lm.delegate = self
        lm.activityType = .other
        lm.pausesLocationUpdatesAutomatically = false
        loadBuffer()
        NotificationCenter.default.addObserver(self, selector: #selector(powerChanged), name: .NSProcessInfoPowerStateDidChange, object: nil)
    }

    // Al arrancar la app (también cuando iOS la despierta en segundo plano) se sigue donde se quedó
    func resume() {
        if mode != "off" { start(mode: mode) }
    }

    func start(mode m: String) {
        mode = m
        defaults.set(m, forKey: "tracegeo.mode")
        if m == "off" { stop(); return }
        let st = lm.authorizationStatus
        if st == .notDetermined {
            lm.requestWhenInUseAuthorization()
            return
        }
        if m == "always" && st == .authorizedWhenInUse && !defaults.bool(forKey: "tracegeo.askedAlways") {
            defaults.set(true, forKey: "tracegeo.askedAlways")
            lm.requestAlwaysAuthorization()
        }
        guard st == .authorizedAlways || st == .authorizedWhenInUse else {
            onAuth?(authString())
            return
        }
        lm.allowsBackgroundLocationUpdates = (m == "always")
        lm.showsBackgroundLocationIndicator = false
        if m == "always" && st == .authorizedAlways {
            // Plan B por si iOS cierra la app: la vuelve a despertar cuando te mueves bastante
            lm.startMonitoringSignificantLocationChanges()
        } else {
            lm.stopMonitoringSignificantLocationChanges()
        }
        goMoving()
    }

    func stop() {
        mode = "off"
        defaults.set("off", forKey: "tracegeo.mode")
        stillTimer?.invalidate(); stillTimer = nil
        lm.stopUpdatingLocation(); updating = false
        lm.stopMonitoringSignificantLocationChanges()
        for r in lm.monitoredRegions where r.identifier == stillRegionId { lm.stopMonitoring(for: r) }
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

    // Devuelve las posiciones guardadas y vacía la lista
    func drain() -> [[String: Any]] {
        let out = buffer
        buffer.removeAll()
        saveBuffer()
        return out
    }

    // MARK: - Moverse y estar quieto

    private func goMoving() {
        still = false
        for r in lm.monitoredRegions where r.identifier == stillRegionId { lm.stopMonitoring(for: r) }
        applyAccuracy()
        if !updating { lm.startUpdatingLocation(); updating = true }
        anchorTime = Date()
        scheduleStillCheck()
    }

    private func goStill(at loc: CLLocation) {
        // Solo con permiso "Siempre": la vigilancia del círculo necesita ese permiso para despertar la app
        guard mode == "always", lm.authorizationStatus == .authorizedAlways else { return }
        still = true
        stillTimer?.invalidate(); stillTimer = nil
        lm.stopUpdatingLocation(); updating = false
        let region = CLCircularRegion(center: loc.coordinate, radius: 150, identifier: stillRegionId)
        region.notifyOnExit = true
        region.notifyOnEntry = false
        lm.startMonitoring(for: region)
    }

    private func scheduleStillCheck() {
        stillTimer?.invalidate()
        stillTimer = Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in
            guard let self = self, !self.still, self.mode == "always" else { return }
            if Date().timeIntervalSince(self.anchorTime) >= 180, let loc = self.anchor ?? self.lm.location {
                self.goStill(at: loc)
            }
        }
    }

    private func applyAccuracy() {
        let low = ProcessInfo.processInfo.isLowPowerModeEnabled
        if fast {
            lm.desiredAccuracy = kCLLocationAccuracyHundredMeters
            lm.distanceFilter = low ? 250 : 120
        } else {
            lm.desiredAccuracy = low ? kCLLocationAccuracyHundredMeters : kCLLocationAccuracyNearestTenMeters
            lm.distanceFilter = low ? 60 : 30
        }
    }

    @objc private func powerChanged() {
        DispatchQueue.main.async { if self.updating { self.applyAccuracy() } }
    }

    // MARK: - Posiciones guardadas en el móvil

    private func loadBuffer() {
        guard let d = try? Data(contentsOf: fileURL),
              let a = try? JSONSerialization.jsonObject(with: d) as? [[String: Any]] else { return }
        buffer = a
    }

    private func saveBuffer() {
        if let d = try? JSONSerialization.data(withJSONObject: buffer) {
            try? d.write(to: fileURL, options: .atomic)
        }
    }

    // MARK: - CLLocationManagerDelegate

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        var added = false
        for loc in locations {
            let acc = loc.horizontalAccuracy
            guard acc >= 0, acc <= 100 else { continue }
            if still && mode != "off" { goMoving() }
            let jitter = max(50, acc)
            if let a = anchor, loc.distance(from: a) < jitter {
                // quieto: el GPS baila unos metros, no cuenta como moverse
            } else {
                anchor = loc
                anchorTime = Date()
            }
            let kmh = loc.speed >= 0 ? loc.speed * 3.6 : -1
            let nowFast = kmh > 30
            if nowFast != fast { fast = nowFast; applyAccuracy() }
            var p: [String: Any] = [
                "la": loc.coordinate.latitude,
                "ln": loc.coordinate.longitude,
                "ac": acc,
                "t": loc.timestamp.timeIntervalSince1970 * 1000
            ]
            if loc.verticalAccuracy >= 0 { p["al"] = loc.altitude }
            if loc.speed >= 0 { p["sp"] = loc.speed }
            buffer.append(p)
            added = true
        }
        if added {
            if buffer.count > maxPoints { buffer.removeFirst(buffer.count - maxPoints) }
            saveBuffer()
            onPoints?()
        }
    }

    func locationManager(_ manager: CLLocationManager, didExitRegion region: CLRegion) {
        if region.identifier == stillRegionId && mode != "off" { goMoving() }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        onAuth?(authString())
        let st = manager.authorizationStatus
        if mode != "off" && (st == .authorizedAlways || st == .authorizedWhenInUse) {
            start(mode: mode)
        }
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        // Sin señal un momento (túnel, interior): se sigue intentando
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
        CAPPluginMethod(name: "drain", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "status", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "openSettings", returnType: CAPPluginReturnPromise)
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
        let mode = call.getString("mode") ?? "always"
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

    @objc func drain(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            call.resolve(["points": TraceGeo.shared.drain()])
        }
    }

    @objc func status(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            call.resolve(["auth": TraceGeo.shared.authString(), "mode": TraceGeo.shared.mode, "still": TraceGeo.shared.isStill])
        }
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

/* Pantalla de Capacitor que registra el GPS de Trace Map */
class TraceBridgeViewController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(TraceGeoPlugin())
    }
}
