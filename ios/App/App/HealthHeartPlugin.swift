import AVFoundation
import Capacitor
import HealthKit
import Photos
import UIKit

@objc(HealthHeartPlugin)
public class HealthHeartPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "HealthHeartPlugin"
    public let jsName = "HealthHeart"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "requestAuthorization", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "start", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "query", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "latest", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "watchStart", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "watchStop", returnType: CAPPluginReturnPromise)
    ]

    private let store = HKHealthStore()
    private let hrType = HKQuantityType.quantityType(forIdentifier: .heartRate)!
    private let bpmUnit = HKUnit.count().unitDivided(by: .minute())
    private var liveQuery: HKAnchoredObjectQuery?
    /// MirrorReceiver on iOS 17+, nil otherwise.
    private var mirror: AnyObject?

    override public func load() {
        if #available(iOS 17.0, *) {
            let receiver = MirrorReceiver { [weak self] row in
                DispatchQueue.main.async { self?.notifyListeners("sample", data: row) }
            }
            mirror = receiver
            // The watch workout mirrors itself here; each reading arrives as data.
            store.workoutSessionMirroringStartHandler = { session in
                receiver.attach(session)
            }
        }
    }

    /// Opens PlungeTX on the paired Apple Watch and starts its workout, so the
    /// watch measures heart rate every few seconds and streams it here.
    @objc func watchStart(_ call: CAPPluginCall) {
        guard #available(iOS 17.0, *), HKHealthStore.isHealthDataAvailable() else {
            call.resolve(["started": false, "reason": "unsupported"])
            return
        }
        let config = HKWorkoutConfiguration()
        config.activityType = .other
        config.locationType = .indoor
        store.startWatchApp(with: config) { success, error in
            if success {
                call.resolve(["started": true])
            } else {
                call.resolve(["started": false, "reason": "error", "message": error?.localizedDescription ?? "Could not reach the Apple Watch."])
            }
        }
    }

    /// Ends the watch workout when the iPhone session ends.
    @objc func watchStop(_ call: CAPPluginCall) {
        if #available(iOS 17.0, *), let receiver = mirror as? MirrorReceiver {
            receiver.end()
        }
        call.resolve()
    }

    @objc func requestAuthorization(_ call: CAPPluginCall) {
        // The system sheet only appears if this runs on the main thread.
        // Read access is not reported by authorizationStatus or by a follow-up
        // query (those come back notDetermined or sharingDenied either way),
        // so a completed request with no error is success.
        DispatchQueue.main.async {
            guard HKHealthStore.isHealthDataAvailable() else {
                call.resolve([
                    "granted": false,
                    "reason": "unavailable",
                    "message": "Health data is not available on this iPhone."
                ])
                return
            }
            // Workouts are shared so the Apple Watch session can be mirrored
            // here and saved as a workout for the Activity rings.
            self.store.requestAuthorization(toShare: [HKObjectType.workoutType()], read: [self.hrType]) { success, error in
                if let error = error {
                    call.resolve([
                        "granted": false,
                        "reason": "error",
                        "message": error.localizedDescription
                    ])
                    return
                }
                if !success {
                    call.resolve([
                        "granted": false,
                        "reason": "error",
                        "message": "Health authorization did not complete."
                    ])
                    return
                }
                call.resolve(["granted": true])
            }
        }
    }

    @objc func start(_ call: CAPPluginCall) {
        stopQuery()
        let startMs = call.getDouble("start") ?? Date().timeIntervalSince1970 * 1000
        let start = Date(timeIntervalSince1970: startMs / 1000)
        let predicate = HKQuery.predicateForSamples(withStart: start, end: nil, options: .strictStartDate)
        let query = HKAnchoredObjectQuery(type: hrType, predicate: predicate, anchor: nil, limit: HKObjectQueryNoLimit) { [weak self] _, samples, _, _, _ in
            self?.emit(samples)
        }
        query.updateHandler = { [weak self] _, samples, _, _, _ in
            self?.emit(samples)
        }
        liveQuery = query
        store.execute(query)
        call.resolve()
    }

    @objc func stop(_ call: CAPPluginCall) {
        stopQuery()
        call.resolve()
    }

    @objc func query(_ call: CAPPluginCall) {
        let startMs = call.getDouble("start") ?? 0
        let endMs = call.getDouble("end") ?? Date().timeIntervalSince1970 * 1000
        let start = Date(timeIntervalSince1970: startMs / 1000)
        let end = Date(timeIntervalSince1970: endMs / 1000)
        let predicate = HKQuery.predicateForSamples(withStart: start, end: end, options: .strictStartDate)
        let sort = NSSortDescriptor(key: HKSampleSortIdentifierEndDate, ascending: true)
        let sampleQuery = HKSampleQuery(sampleType: hrType, predicate: predicate, limit: HKObjectQueryNoLimit, sortDescriptors: [sort]) { [weak self] _, samples, error in
            guard let self = self else { return }
            if let hk = error as? HKError, hk.code == .errorAuthorizationDenied {
                call.resolve(["samples": []])
                return
            }
            call.resolve(["samples": self.payload(samples)])
        }
        store.execute(sampleQuery)
    }

    /// Newest heart-rate sample from the last 10 minutes, for the line under the timer.
    @objc func latest(_ call: CAPPluginCall) {
        let start = Date().addingTimeInterval(-10 * 60)
        let predicate = HKQuery.predicateForSamples(withStart: start, end: Date(), options: .strictStartDate)
        let sort = NSSortDescriptor(key: HKSampleSortIdentifierEndDate, ascending: false)
        let sampleQuery = HKSampleQuery(sampleType: hrType, predicate: predicate, limit: 1, sortDescriptors: [sort]) { [weak self] _, samples, _ in
            let row = self?.payload(samples).first
            DispatchQueue.main.async {
                if let row = row {
                    call.resolve(["sample": row])
                } else {
                    call.resolve([:])
                }
            }
        }
        store.execute(sampleQuery)
    }

    private func stopQuery() {
        if let liveQuery = liveQuery {
            store.stop(liveQuery)
        }
        liveQuery = nil
    }

    private func emit(_ samples: [HKSample]?) {
        let rows = payload(samples)
        guard !rows.isEmpty else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            for row in rows {
                self.notifyListeners("sample", data: row)
            }
        }
    }

    private func payload(_ samples: [HKSample]?) -> [[String: Any]] {
        guard let quantities = samples as? [HKQuantitySample] else { return [] }
        return quantities.map { sample in
            [
                "bpm": Int(sample.quantity.doubleValue(for: bpmUnit).rounded()),
                "t": sample.endDate.timeIntervalSince1970 * 1000
            ]
        }
    }
}

@objc(AudioMixPlugin)
public class AudioMixPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "AudioMixPlugin"
    public let jsName = "AudioMix"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "begin", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "duck", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "end", returnType: CAPPluginReturnPromise)
    ]

    private let session = AVAudioSession.sharedInstance()

    private func mix(duck: Bool) {
        var options: AVAudioSession.CategoryOptions = [.mixWithOthers]
        if duck { options.insert(.duckOthers) }
        try? session.setCategory(.playback, mode: .default, options: options)
        try? session.setActive(true)
    }

    @objc func begin(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.mix(duck: false)
            call.resolve()
        }
    }

    @objc func duck(_ call: CAPPluginCall) {
        let on = call.getBool("on") ?? false
        DispatchQueue.main.async {
            self.mix(duck: on)
            call.resolve()
        }
    }

    @objc func end(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            try? self.session.setActive(false, options: .notifyOthersOnDeactivation)
            call.resolve()
        }
    }
}

/// Receives the Apple Watch workout mirrored to this iPhone and turns each
/// heart-rate message into a sample for the timer screen.
@available(iOS 17.0, *)
final class MirrorReceiver: NSObject, HKWorkoutSessionDelegate {
    private let onSample: ([String: Any]) -> Void
    private var session: HKWorkoutSession?

    init(onSample: @escaping ([String: Any]) -> Void) {
        self.onSample = onSample
    }

    func attach(_ session: HKWorkoutSession) {
        self.session = session
        session.delegate = self
    }

    func end() {
        guard let session else { return }
        let data = Data("end".utf8)
        session.sendToRemoteWorkoutSession(data: data) { _, _ in }
        self.session = nil
    }

    func workoutSession(_ workoutSession: HKWorkoutSession, didChangeTo toState: HKWorkoutSessionState, from fromState: HKWorkoutSessionState, date: Date) {
        if toState == .ended || toState == .stopped {
            if session === workoutSession { session = nil }
        }
    }

    func workoutSession(_ workoutSession: HKWorkoutSession, didFailWithError error: Error) {
        if session === workoutSession { session = nil }
    }

    func workoutSession(_ workoutSession: HKWorkoutSession, didReceiveDataFromRemoteWorkoutSession data: [Data]) {
        for item in data {
            guard let json = try? JSONSerialization.jsonObject(with: item) as? [String: Any],
                  let bpm = (json["bpm"] as? NSNumber)?.intValue,
                  let t = (json["t"] as? NSNumber)?.doubleValue else { continue }
            onSample(["bpm": bpm, "t": t, "source": "watch"])
        }
    }

    func workoutSession(_ workoutSession: HKWorkoutSession, didDisconnectFromRemoteDeviceWithError error: Error?) {}
}

/// Saves the share card to Photos. A web view ignores <a download>, so the
/// Save image button needs this in the iPhone app. Asks for add-only access.
@objc(PhotoSavePlugin)
public class PhotoSavePlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "PhotoSavePlugin"
    public let jsName = "PhotoSave"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "saveImage", returnType: CAPPluginReturnPromise)
    ]

    @objc func saveImage(_ call: CAPPluginCall) {
        guard let raw = call.getString("data") else {
            call.resolve(["saved": false, "reason": "error", "message": "No image to save."])
            return
        }
        let base64 = raw.components(separatedBy: ",").last ?? raw
        guard let data = Data(base64Encoded: base64), let image = UIImage(data: data) else {
            call.resolve(["saved": false, "reason": "error", "message": "The image could not be read."])
            return
        }
        PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
            guard status == .authorized || status == .limited else {
                call.resolve(["saved": false, "reason": "denied"])
                return
            }
            PHPhotoLibrary.shared().performChanges({
                PHAssetChangeRequest.creationRequestForAsset(from: image)
            }) { ok, error in
                if ok {
                    call.resolve(["saved": true])
                } else {
                    call.resolve(["saved": false, "reason": "error", "message": error?.localizedDescription ?? "Saving failed."])
                }
            }
        }
    }
}

/// Talks to a MOCREO hub's web portal on the home network so the timer can
/// show the sauna and plunge temperatures. Only private-network addresses are
/// allowed, the portal's login cookie lives in memory for this app session,
/// and HTTP Basic auth is answered with the saved portal password.
@objc(MocreoHubPlugin)
public class MocreoHubPlugin: CAPPlugin, CAPBridgedPlugin, URLSessionTaskDelegate {
    public let identifier = "MocreoHubPlugin"
    public let jsName = "MocreoHub"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "request", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "openSettings", returnType: CAPPluginReturnPromise)
    ]

    /// Opens PlungeTX's page in iPhone Settings, where Local Network can be turned on.
    @objc func openSettings(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if let url = URL(string: UIApplication.openSettingsURLString) {
                UIApplication.shared.open(url)
            }
            call.resolve()
        }
    }

    private var basicUser: String?
    private var basicPass: String?

    private lazy var session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 6
        config.timeoutIntervalForResource = 12
        config.httpShouldSetCookies = true
        config.httpCookieAcceptPolicy = .always
        return URLSession(configuration: config, delegate: self, delegateQueue: nil)
    }()

    static func isHomeNetwork(_ host: String?) -> Bool {
        guard let host = host?.lowercased(), !host.isEmpty else { return false }
        if host.hasSuffix(".local") { return true }
        let parts = host.split(separator: ".").compactMap { Int($0) }
        guard parts.count == 4, parts.allSatisfy({ (0...255).contains($0) }) else { return false }
        switch (parts[0], parts[1]) {
        case (10, _), (192, 168), (169, 254): return true
        case (172, let b) where (16...31).contains(b): return true
        default: return false
        }
    }

    @objc func request(_ call: CAPPluginCall) {
        guard let raw = call.getString("url"), let url = URL(string: raw),
              url.scheme == "http" || url.scheme == "https",
              MocreoHubPlugin.isHomeNetwork(url.host) else {
            call.resolve(["ok": false, "message": "Use the hub's address on your home Wi-Fi, like 192.168.4.231."])
            return
        }
        var req = URLRequest(url: url)
        req.httpMethod = (call.getString("method") ?? "GET").uppercased()
        if let form = call.getObject("form") {
            var allowed = CharacterSet.alphanumerics
            allowed.insert(charactersIn: "-._~")
            let body = form.compactMap { key, value -> String? in
                let text = (value as? String) ?? "\(value)"
                guard let k = key.addingPercentEncoding(withAllowedCharacters: allowed),
                      let v = text.addingPercentEncoding(withAllowedCharacters: allowed) else { return nil }
                return "\(k)=\(v)"
            }.joined(separator: "&")
            req.httpBody = Data(body.utf8)
            req.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        }
        basicUser = call.getString("user")
        basicPass = call.getString("pass")
        session.dataTask(with: req) { data, response, error in
            if let error = error {
                call.resolve(["ok": false, "code": (error as NSError).code, "message": error.localizedDescription])
                return
            }
            let http = response as? HTTPURLResponse
            call.resolve([
                "ok": true,
                "status": http?.statusCode ?? 0,
                "url": http?.url?.absoluteString ?? raw,
                "body": String(decoding: data ?? Data(), as: UTF8.self)
            ])
        }.resume()
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask, didReceive challenge: URLAuthenticationChallenge, completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        let method = challenge.protectionSpace.authenticationMethod
        if (method == NSURLAuthenticationMethodHTTPBasic || method == NSURLAuthenticationMethodHTTPDigest),
           challenge.previousFailureCount == 0, let user = basicUser, let pass = basicPass {
            completionHandler(.useCredential, URLCredential(user: user, password: pass, persistence: .forSession))
        } else {
            completionHandler(.performDefaultHandling, nil)
        }
    }
}

class PlungeBridgeController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        bridge?.registerPluginInstance(HealthHeartPlugin())
        bridge?.registerPluginInstance(AudioMixPlugin())
        bridge?.registerPluginInstance(PhotoSavePlugin())
        bridge?.registerPluginInstance(MocreoHubPlugin())
    }
}
