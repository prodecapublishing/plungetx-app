# iOS release checklist

PlungeTX’s iOS app is the website wrapped with Capacitor, plus HealthKit, a lock-screen timer notification, background audio, haptics, and a keep-awake screen. Builds run in GitHub Actions on a Mac runner. You do not need a Mac to ship a build.

The website at plungetx.com/app and the GitHub Pages copy are unchanged by the shell. The service worker is not registered inside the app, because the voices and music are already in the bundle.

## 1. App Store Connect API key

1. Sign in at [App Store Connect](https://appstoreconnect.apple.com/) with the Apple Developer account (approved 10 Dec 2026).
2. Users and Access → Integrations → App Store Connect API.
3. Generate a key with the **Admin** role (or App Manager, if that role can manage certificates and uploads). Download the `AuthKey_XXXXXXXXXX.p8` file once. Apple will not show it again.
4. Note the **Key ID** (10 characters) and the **Issuer ID** (a UUID at the top of the Keys page).

## 2. Team ID

App Store Connect → Users and Access → People, or [developer.apple.com/account](https://developer.apple.com/account) → Membership details. The Team ID is 10 characters.

## 3. App record and HealthKit

1. App Store Connect → Apps → New App.
2. Platform iOS, name **PlungeTX: Plunge & Sauna Timer**, primary language English, bundle ID **com.plungetx.app**, SKU `plungetx-ios`.
3. If `com.plungetx.app` is not in the bundle ID menu, register it first at developer.apple.com → Identifiers → App IDs. Enable the **HealthKit** capability on that identifier. The app reads heart rate and does not write workouts.
4. Listing text is in `docs/app-store-listing.md`. Privacy policy URL: `https://plungetx.com/app/privacy/`.

## 4. GitHub secrets

Repo **prodecapublishing/plungetx-app** → Settings → Secrets and variables → Actions → New repository secret. Add these four. Names must match.

| Secret | What to paste |
| --- | --- |
| `ASC_KEY_ID` | The Key ID from the API key. |
| `ASC_ISSUER_ID` | The Issuer ID. |
| `ASC_KEY_P8` | The `.p8` file, base64-encoded, one line. On a Mac: `base64 -i AuthKey_XXXXXXXXXX.p8 \| pbcopy` |
| `APPLE_TEAM_ID` | The 10-character Team ID. |

`ASC_KEY_P8` is **base64**, not the raw file. The workflow decodes it.

## 5. Ship a TestFlight build

Actions → **iOS** → Run workflow. Leave the default branch as `main`.

Two jobs run:

- **simulator** builds an unsigned iOS Simulator app. It does not need the secrets. It is the compile check, and it also runs on every push to `main`.
- **testflight** runs only when you start the workflow by hand. It signs with the API key, uses automatic signing, increments the build number from the GitHub run number, and uploads to TestFlight.

The first signed build can fail if the App ID does not exist yet or HealthKit is not enabled on it. Create the identifier, turn on HealthKit, and run the workflow again. You do not need a Mac for that retry.

After the upload, App Store Connect → TestFlight. The first build waits on export compliance. The app sets “no non-exempt encryption,” so that question should clear itself. Add yourself as an internal tester.

## 6. What the phone build does that the website does not

- Settings shows **Show heart rate (Apple Health)**. Turning it on asks to read heart rate. If you deny it, the switch stays off and the session still runs.
- During a plunge, sauna, or contrast session the timer shows the latest beats per minute and how long ago that sample was. Apple Watch writes those samples to Health. Without a workout running on the watch they often arrive late, or not at all if there is no watch.
- The summary after the session, and the same screen from History, shows duration. When samples exist it also shows average, max, min, and a trend. Contrast paints hot and cold bands on that trend.
- A local notification fires when the timer ends in the background.
- Coach audio keeps the playback audio session so it can continue with the screen locked.
- The screen stays awake during a session, and phase changes use haptics.

Breathing sessions do not read heart rate.

True beat-by-beat heart rate, the kind a workout shows, needs a watchOS companion that starts an `HKWorkoutSession`. That is a second app target, a watch UI, and WatchConnectivity so the phone can start and stop the workout. It is a few hundred lines of Swift, not a change to this web app. It is not in this build. Without it, the iPhone can only show samples Health already has, and those can lag.
