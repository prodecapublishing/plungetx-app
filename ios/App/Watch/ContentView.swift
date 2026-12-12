import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var workout: WorkoutManager

    private let heat = Color(red: 0.88, green: 0.54, blue: 0.24)
    private let heart = Color(red: 1.0, green: 0.35, blue: 0.37)

    var body: some View {
        VStack(spacing: 6) {
            if workout.running {
                TimelineView(.periodic(from: .now, by: 1)) { context in
                    Text(elapsed(at: context.date))
                        .font(.system(.title3, design: .rounded).monospacedDigit())
                        .foregroundStyle(heat)
                }
                HStack(alignment: .firstTextBaseline, spacing: 4) {
                    Image(systemName: "heart.fill")
                        .foregroundStyle(heart)
                        .symbolEffect(.pulse, isActive: workout.bpm != nil)
                    Text(workout.bpm.map(String.init) ?? "--")
                        .font(.system(size: 52, weight: .bold, design: .rounded).monospacedDigit())
                    Text("BPM")
                        .font(.caption2.weight(.semibold))
                        .foregroundStyle(.secondary)
                }
                Text("Live on your iPhone")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Button("End", role: .destructive) { workout.end() }
                    .tint(heat)
            } else {
                Text("PlungeTX")
                    .font(.headline)
                Text("Start a session on your iPhone and heart rate shows up here and on the timer.")
                    .font(.footnote)
                    .multilineTextAlignment(.center)
                    .foregroundStyle(.secondary)
                Button("Start heart rate") { workout.start() }
                    .tint(heat)
            }
            if let message = workout.message {
                Text(message)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
            }
        }
        .padding(.horizontal, 4)
    }

    private func elapsed(at date: Date) -> String {
        guard let start = workout.startDate else { return "0:00" }
        let seconds = max(0, Int(date.timeIntervalSince(start)))
        return String(format: "%d:%02d", seconds / 60, seconds % 60)
    }
}
