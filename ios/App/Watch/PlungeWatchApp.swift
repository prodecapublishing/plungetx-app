import HealthKit
import SwiftUI
import WatchKit

/// Receives the workout the iPhone asks for when a PlungeTX session starts.
final class WatchDelegate: NSObject, WKApplicationDelegate {
    func handle(_ workoutConfiguration: HKWorkoutConfiguration) {
        Task { @MainActor in
            WorkoutManager.shared.start(workoutConfiguration)
        }
    }
}

@main
struct PlungeWatchApp: App {
    @WKApplicationDelegateAdaptor(WatchDelegate.self) private var delegate

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(WorkoutManager.shared)
        }
    }
}
