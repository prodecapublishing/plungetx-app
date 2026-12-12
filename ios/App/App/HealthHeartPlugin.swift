import Capacitor
import HealthKit

@objc(HealthHeartPlugin)
public class HealthHeartPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "HealthHeartPlugin"
    public let jsName = "HealthHeart"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "requestAuthorization", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "start", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "query", returnType: CAPPluginReturnPromise)
    ]

    private let store = HKHealthStore()
    private let hrType = HKQuantityType.quantityType(forIdentifier: .heartRate)!
    private let bpmUnit = HKUnit.count().unitDivided(by: .minute())
    private var liveQuery: HKAnchoredObjectQuery?

    @objc func requestAuthorization(_ call: CAPPluginCall) {
        guard HKHealthStore.isHealthDataAvailable() else {
            call.resolve(["granted": false, "reason": "unavailable"])
            return
        }
        store.requestAuthorization(toShare: [], read: [hrType]) { [weak self] success, error in
            guard let self = self else { return }
            if !success || error != nil {
                call.resolve(["granted": false, "reason": "denied"])
                return
            }
            let probe = HKSampleQuery(sampleType: self.hrType, predicate: nil, limit: 1, sortDescriptors: nil) { _, _, probeError in
                if let hk = probeError as? HKError, hk.code == .errorAuthorizationDenied || hk.code == .errorAuthorizationNotDetermined {
                    call.resolve(["granted": false, "reason": "denied"])
                    return
                }
                call.resolve(["granted": true])
            }
            self.store.execute(probe)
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

    private func stopQuery() {
        if let liveQuery = liveQuery {
            store.stop(liveQuery)
        }
        liveQuery = nil
    }

    private func emit(_ samples: [HKSample]?) {
        let rows = payload(samples)
        guard !rows.isEmpty else { return }
        for row in rows {
            notifyListeners("sample", data: row)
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

class PlungeBridgeController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        bridge?.registerPluginInstance(HealthHeartPlugin())
    }
}
