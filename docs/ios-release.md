# iOS release checklist

PlungeTX’s iOS app is the website wrapped with Capacitor, plus HealthKit, a lock-screen timer notification, background audio, haptics, and a keep-awake screen. Builds run in GitHub Actions on a Mac runner. You do not need a Mac to ship a build.

The website at plungetx.com/app and the GitHub Pages copy are unchanged by the shell. The service worker is not registered inside the app, because the voices and music are already in the bundle.

## 1. App Store Connect API key

1. Sign in at [App Store Connect](https://appstoreconnect.apple.com/) with the Apple Developer account (approved 10 Dec 2026).
2. Users and Access → Integrations → App Store Connect API.
3. Generate a key with the **Admin** role (or App Manager, if that role can manage certificates and uploads). Download the `AuthKey_XXXXXXXXXX.p8` file once. Apple will not show it again.
4. Note the **Key ID** (10 characters) and the **Issuer ID** (a UUID at the top of the Keys page).

## 2. What is already registered

These are hardcoded in the Xcode project. They are not secrets.

| Item | Value |
| --- | --- |
| Team | BLAMB INVESTMENTS LLC |
| Team ID | `S7AR9S7F9C` |
| Bundle ID | `com.plungetx.app` (explicit App ID, HealthKit on) |
| App Store Connect name | PlungeTX: Plunge & Sauna Timer |
| Apple ID | `6846508018` |
| SKU | `plungetx-ios` |

## 3. GitHub secrets

Repo **prodecapublishing/plungetx-app** → Settings → Secrets and variables → Actions → New repository secret. Three secrets. Names must match. Do not add `APPLE_TEAM_ID`.

| Secret | What to paste |
| --- | --- |
| `ASC_KEY_ID` | The Key ID, 10 characters, from the API key page. |
| `ASC_ISSUER_ID` | The Issuer ID, the UUID at the top of that page. |
| `ASC_KEY_P8` | The `.p8` file as **one line of base64**. Not the PEM text. |

`ASC_KEY_P8` is base64 of the whole file, including the `-----BEGIN PRIVATE KEY-----` and `-----END PRIVATE KEY-----` lines. On a Mac, after you download `AuthKey_XXXXXXXXXX.p8`:

```bash
base64 -i AuthKey_XXXXXXXXXX.p8 | pbcopy
```

Paste that clipboard into the secret. It is one long line of letters, numbers, `+`, `/`, and maybe `=` at the end. It must not contain `BEGIN PRIVATE KEY`. The workflow base64-decodes it back into the `.p8` before signing.

## 5. Ship a TestFlight build

Actions → **iOS** → Run workflow. Leave the default branch as `main`.

Two jobs run:

- **simulator** builds an unsigned iOS Simulator app. It does not need the secrets. It is the compile check, and it also runs on every push to `main`.
- **testflight** runs only when you start the workflow by hand. It signs with the API key, uses automatic signing, increments the build number from the GitHub run number, and uploads to TestFlight.

The App ID, HealthKit, and the App Store Connect record are already in place, so the first signed build only needs the three secrets above. You do not need a Mac for that run.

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
