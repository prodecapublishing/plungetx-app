import Foundation
import HealthKit
import WatchKit

/// Runs the watch workout that makes Apple Watch measure heart rate every few
/// seconds, and mirrors it to the iPhone so the timer screen shows it live.
///
/// The iPhone starts this with HKHealthStore.startWatchApp(toHandle:) when a
/// plunge, sauna, or contrast session begins, and ends it from the mirrored
/// session when the iPhone session ends. The workout can also be started and
/// ended on the watch itself.
@MainActor
final class WorkoutManager: NSObject, ObservableObject {
    static let shared = WorkoutManager()

    @Published var bpm: Int?
    @Published var running = false
    @Published var startDate: Date?
    @Published var message: String?

    private let store = HKHealthStore()
    private var session: HKWorkoutSession?
    private var builder: HKLiveWorkoutBuilder?

    private let heartRate = HKQuantityType(.heartRate)
    private let bpmUnit = HKUnit.count().unitDivided(by: .minute())

    func requestAuthorization() async -> Bool {
        guard HKHealthStore.isHealthDataAvailable() else { return false }
        do {
            try await store.requestAuthorization(
                toShare: [HKObjectType.workoutType()],
                read: [heartRate]
            )
            return true
        } catch {
            message = error.localizedDescription
            return false
        }
    }

    func start(_ configuration: HKWorkoutConfiguration? = nil) {
        if running { return }
        Task {
            guard await requestAuthorization() else {
                message = message ?? "Allow PlungeTX in the Health app to see heart rate."
                return
            }
            let config = configuration ?? {
                let c = HKWorkoutConfiguration()
                c.activityType = .other
                c.locationType = .indoor
                return c
            }()
            do {
                let session = try HKWorkoutSession(healthStore: store, configuration: config)
                let builder = session.associatedWorkoutBuilder()
                builder.dataSource = HKLiveWorkoutDataSource(healthStore: store, workoutConfiguration: config)
                session.delegate = self
                builder.delegate = self
                self.session = session
                self.builder = builder
                let now = Date()
                startDate = now
                bpm = nil
                message = nil
                running = true
                // Mirroring is what lets the iPhone receive each reading.
                try? await session.startMirroringToCompanionDevice()
                session.startActivity(with: now)
                try await builder.beginCollection(at: now)
            } catch {
                message = error.localizedDescription
                running = false
            }
        }
    }

    func end() {
        guard let session else { return }
        if session.state == .running || session.state == .paused {
            session.end()
        }
    }

    private func finish() {
        guard let builder else { reset(); return }
        Task {
            do {
                try await builder.endCollection(at: Date())
                _ = try await builder.finishWorkout()
            } catch {
                // The phone already has the readings it needs for the summary.
            }
            reset()
        }
    }

    private func reset() {
        running = false
        session = nil
        builder = nil
    }

    private func send(bpm: Int, at date: Date) {
        guard let session else { return }
        let payload: [String: Any] = ["bpm": bpm, "t": date.timeIntervalSince1970 * 1000]
        guard let data = try? JSONSerialization.data(withJSONObject: payload) else { return }
        Task { try? await session.sendToRemoteWorkoutSession(data: data) }
    }
}

extension WorkoutManager: HKWorkoutSessionDelegate {
    nonisolated func workoutSession(
        _ workoutSession: HKWorkoutSession,
        didChangeTo toState: HKWorkoutSessionState,
        from fromState: HKWorkoutSessionState,
        date: Date
    ) {
        if toState == .stopped {
            Task { @MainActor in self.session?.end() }
        }
        if toState == .ended {
            Task { @MainActor in self.finish() }
        }
    }

    nonisolated func workoutSession(_ workoutSession: HKWorkoutSession, didFailWithError error: Error) {
        Task { @MainActor in
            self.message = error.localizedDescription
            self.finish()
        }
    }

    /// The iPhone sends "end" when its session finishes.
    nonisolated func workoutSession(_ workoutSession: HKWorkoutSession, didReceiveDataFromRemoteWorkoutSession data: [Data]) {
        let ended = data.contains { String(data: $0, encoding: .utf8) == "end" }
        if ended {
            Task { @MainActor in self.end() }
        }
    }

    nonisolated func workoutSession(_ workoutSession: HKWorkoutSession, didDisconnectFromRemoteDeviceWithError error: Error?) {}
}

extension WorkoutManager: HKLiveWorkoutBuilderDelegate {
    nonisolated func workoutBuilderDidCollectEvent(_ workoutBuilder: HKLiveWorkoutBuilder) {}

    nonisolated func workoutBuilder(_ workoutBuilder: HKLiveWorkoutBuilder, didCollectDataOf collectedTypes: Set<HKSampleType>) {
        let type = HKQuantityType(.heartRate)
        guard collectedTypes.contains(type),
              let stats = workoutBuilder.statistics(for: type),
              let quantity = stats.mostRecentQuantity() else { return }
        let value = Int(quantity.doubleValue(for: HKUnit.count().unitDivided(by: .minute())).rounded())
        let date = stats.mostRecentQuantityDateInterval()?.end ?? Date()
        Task { @MainActor in
            self.bpm = value
            self.send(bpm: value, at: date)
        }
    }
}
