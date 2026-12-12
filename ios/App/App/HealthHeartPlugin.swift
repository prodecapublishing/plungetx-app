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
        CAPPluginMethod(name: "latest", returnType: CAPPluginReturnPromise)
    ]

    private let store = HKHealthStore()
    private let hrType = HKQuantityType.quantityType(forIdentifier: .heartRate)!
    private let bpmUnit = HKUnit.count().unitDivided(by: .minute())
    private var liveQuery: HKAnchoredObjectQuery?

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
            self.store.requestAuthorization(toShare: [], read: [self.hrType]) { success, error in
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

class PlungeBridgeController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        bridge?.registerPluginInstance(HealthHeartPlugin())
        bridge?.registerPluginInstance(AudioMixPlugin())
        bridge?.registerPluginInstance(PhotoSavePlugin())
    }
}
