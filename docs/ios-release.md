# PlungeTX iOS

This file is the record of the iOS app: the Apple account, the App Store Connect app, how a build is signed, and how the shell relates to the website. The private key is not in this repo.

Store listing copy (description, keywords, review notes) lives in [app-store-listing.md](app-store-listing.md).

## Apple account

| Item | Value |
| --- | --- |
| Team | BLAMB INVESTMENTS LLC |
| Team ID | `S7AR9S7F9C` |
| Company Name on the app | BLAMB INVESTMENTS LLC |
| Apple Developer Program | Approved 10 Dec 2026 |

Team ID and bundle ID are hardcoded in `ios/App/App.xcodeproj` (`DEVELOPMENT_TEAM`, `PRODUCT_BUNDLE_IDENTIFIER`). They are not secrets. Do not add an `APPLE_TEAM_ID` GitHub secret.

## App ID

| Item | Value |
| --- | --- |
| Bundle ID | `com.plungetx.app` |
| Type | Explicit |
| HealthKit | Enabled (read heart rate; save workouts tracked with Apple Watch) |
| Registered | 12 Dec 2026 |

## App Store Connect app

| Item | Value |
| --- | --- |
| Name | PlungeTX: Plunge & Sauna Timer |
| Apple ID | `6846508018` |
| SKU | `plungetx-ios` |
| Primary language | English (U.S.) |
| Record | https://appstoreconnect.apple.com/apps/6846508018/distribution/info |

## App Store Connect API

Team access was requested and approved on 12 Dec 2026.

| Item | Value |
| --- | --- |
| Team key name | PlungeTX CI |
| Role | Admin |
| Key ID | `Q35P64G6W5` |
| Issuer ID | `c6dd6add-8a4a-494a-acea-ff462018ccf4` |
| Previous key | `AV8TM72L7U` was App Manager. It could not cloud-sign. It is unused. |

The `.p8` can be downloaded only once. It is **not** in this repo, not in git history, and not in a workflow log. The only copy is on Brad’s assistant computer. Brad should keep a backup in his password manager.

If that file is lost: App Store Connect → Users and Access → Integrations → revoke **PlungeTX CI**, create a new key, and replace the three repo secrets below. The Key ID will change. The Issuer ID usually stays the same.

## Repo secrets

Repository: [prodecapublishing/plungetx-app](https://github.com/prodecapublishing/plungetx-app).

Adding a secret needs a repo admin, which is the **prodecapublishing** account.

1. Open the repo on GitHub.
2. Settings → Secrets and variables → Actions.
3. New repository secret. Create these three. Names must match.

| Secret | What to paste |
| --- | --- |
| `ASC_KEY_ID` | `Q35P64G6W5` |
| `ASC_ISSUER_ID` | `c6dd6add-8a4a-494a-acea-ff462018ccf4` |
| `ASC_KEY_P8` | One line of base64 of the entire `.p8` file. Not the PEM text. |

On the computer that has the `.p8`:

```bash
base64 -i AuthKey_Q35P64G6W5.p8 | pbcopy
```

Paste that clipboard into `ASC_KEY_P8`. It is one line of letters, numbers, `+`, `/`, and maybe `=` at the end. It must not contain `BEGIN PRIVATE KEY`. The workflow base64-decodes it back into the key before signing. The decoded file still starts with `-----BEGIN PRIVATE KEY-----`.

## How to ship a build

You do not need a Mac. GitHub Actions uses a macOS runner.

1. Actions → **iOS** → Run workflow → branch `main`.
2. **simulator** always builds an unsigned iOS Simulator app. It does not need the secrets. It also runs on every push to `main` and on every pull request into `main` (the signed job never runs on a pull request). A green run means the Xcode project still compiles.
3. **testflight** runs only from that manual start. It signs two bundles: `com.plungetx.app` with profile PlungeTXAppStore and the watch app `com.plungetx.app.watchkitapp` with profile PlungeTXWatchAppStore. `scripts/asc-distribute.py` registers the watch App ID with HealthKit the first time it runs, makes a fresh profile for each, and maps both in the export options. The entitlement gate checks HealthKit on the iPhone app and on `Watch/PlungeTXWatch.app`. `workflow_dispatch` from this token returns 403, so start it in the browser. `scripts/asc-distribute.py` uses Admin key `Q35P64G6W5` to create an Apple Distribution certificate (imported as a legacy PKCS#12 into a temporary keychain) and a **fresh** `IOS_APP_STORE` profile named PlungeTXAppStore for `com.plungetx.app`. Older profiles are deleted first, because HealthKit was turned on after some of them were made. The profile is installed under the UUID inside the profile, not the App Store Connect resource id. No extra secret is required. If the team already has two distribution certificates, the oldest is revoked first. A certificate created by a failed run is revoked before the job exits. The one used for a successful upload is left in place until the next run. Only the App target is archived with manual signing (`CODE_SIGN_STYLE=Manual`, `Apple Distribution`, `PROVISIONING_PROFILE_SPECIFIER=PlungeTXAppStore`, the profile UUID, team `S7AR9S7F9C`, `CODE_SIGN_ENTITLEMENTS=App/App.entitlements`). `npx cap sync ios` must not replace that entitlements path. Export uses method `app-store-connect`, `signingStyle` manual, and maps `com.plungetx.app` to PlungeTXAppStore. Before upload the job unzips the IPA, runs `codesign -d --entitlements :-` and `security cms -D` on `embedded.mobileprovision`, and fails unless both contain `com.apple.developer.healthkit`. It also fails if `public/audio/music/stillness.mp3`, `first-light.mp3`, `soft-rain.mp3`, or `afterburn.mp3` is missing. The build number is the GitHub run number. Automatic signing plus an Apple Distribution identity is rejected by Xcode, which is why build 19 failed. `AV8TM72L7U` was App Manager and is unused.
4. Open [the app in App Store Connect](https://appstoreconnect.apple.com/apps/6846508018/distribution/info) → TestFlight. The app declares no non-exempt encryption, so export compliance should clear itself. Add yourself as an internal tester and install on a phone.
5. When the build is good, submit it for App Review from the same record. Screenshots and the age-rating questionnaire have to be filled in there first. Listing text is in [app-store-listing.md](app-store-listing.md).

## Architecture

The iPhone app is a Capacitor shell around this repo’s static site. `scripts/stage-www.mjs` copies the site into `www/`, and `npx cap sync ios` copies that into the Xcode app. Voices, music, fonts, and icons are in the bundle, so a session works with no network. The service worker is not registered inside the shell (`js/native.js` checks for Capacitor). On the website it still is, and the cache name is `plungetx-app-v7`.

GitHub Pages (`.github/workflows/pages.yml`) publishes only the web app: HTML, CSS, JS, audio, fonts, icons, the service worker, and `privacy/`. It does not upload `ios/`, `node_modules`, docs, or the Capacitor config. The first uploads that included `ios/` failed because `ios/App/CapApp-SPM/symlinks/capacitor-ios` points at `node_modules/@capacitor/ios`, which is not in a Pages checkout. `tar` then exited with “File removed before we read it,” and github.io stayed on the previous build until the staging step landed.

https://plungetx.com/app/ is the same web files copied into `app/` in [prodecapublishing/PlungeTX](https://github.com/prodecapublishing/PlungeTX). The marketing site and `CNAME` stay in that repo. The heart-rate switch is in the HTML with the `hidden` attribute, and the script shows it only when Capacitor reports a native app. In a browser, Settings says heart rate is available in the iPhone app.

## Features

**Music.** Gulf Drift and the other cold beds are oscillators. There is no Gulf Drift file to probe. First Light, Soft Rain, and Stillness are local MPEG-1 Layer III files at 44.1 kHz, stereo, 128 kbps (`audio/music/first-light.mp3`, `soft-rain.mp3`, `stillness.mp3`). They are not remote, so there is no MIME type or range request. They are copied into the app at `Payload/App.app/public/audio/music/` with those exact names. The heat tracks were silent because the player decoded each file into one buffer (Stillness is about 119 MB of PCM) and ignored the failure. They now play from an audio element. `audio.play()` rejections and `audio.error` are logged. Start and Preview call `play()` and `AudioContext.resume()` in the tap, before any later await. Choosing **My own music** plays no PlungeTX track. WebKit plays `<audio>` in its own process with its own audio session, so the app’s session alone did not stop Spotify from being paused (still broken in builds 24–38). With My own music, `js/audio.js` now sets `navigator.audioSession.type` to `ambient` for the session and `transient` while a voice cue speaks, then `auto` when the session ends. In ambient mode the coach voice follows the ring/silent switch. On iPhone the app session also uses playback with `mixWithOthers`, adds `duckOthers` only while a voice cue plays, and deactivates with `notifyOthersOnDeactivation` so Spotify or Apple Music is not stopped.

**Heart rate.** Settings → Show heart rate (Apple Health), iPhone only. Turning it on always calls `requestAuthorization` for heart-rate read, on the main thread. HealthKit does not reveal whether a read was allowed, so the switch stays on when that call finishes without an error. Empty samples can mean no watch or a previous denial. The hint tells you to turn it on under Health → your profile → Apps → PlungeTX. A denial or a missing plugin leaves the switch off and shows the error. The session still runs. During a plunge, sauna, or contrast session a large reading directly under the timer shows a heart that beats at the current BPM, the BPM in display type, and how old the reading is (“just now”, “12s ago”, “3 min ago”). It starts from the newest sample in the last 10 minutes. New samples arrive from an anchored query’s update handler, and the app also re-reads the latest sample every 5 seconds while the countdown runs (paused with the session, stopped when it ends). A reading older than 60 seconds is dimmed, stops beating, and adds the hint to start an Apple Watch workout. The element is built once and updated in place, because the session loop repaints it every 200 ms. With no sample yet, the line says “Start a workout on your Apple Watch for live updates”. After the session, and from each row in History, the summary shows duration. With at least two samples it also shows average, max, min, and a BPM trend. Contrast paints orange heat bands and teal cold bands. Breathing does not read heart rate. Nothing is written back to Health.

**Save image.** A web view ignores `<a download>`, so in the iPhone app the share sheet’s Save image button calls the native `PhotoSave` plugin, which asks for add-only Photos access (`NSPhotoLibraryAddUsageDescription`) and writes the card to Photos. If access is denied it says where to turn it on; if the plugin is missing it falls back to the system share sheet. The website still downloads the PNG.

**MOCREO sensors.** Settings → Sauna & plunge sensors (iPhone only). With the switch on, PlungeTX reads a MOCREO H1 hub's web portal on the home Wi-Fi: it fetches `http://<hub IP>/sensors`, logs in through the portal's form (or HTTP Basic) when asked, and parses each sensor as model, serial, temperature, unit and "Last updated" age (`js/hub.js`). Find sensors lists them; each can be set to Hot (sauna), Cold (plunge) or Off, one sensor per role. During sauna, plunge and contrast the app re-reads every 15 seconds, shows the assigned sensor under the BPM, and a reading no older than 10 minutes becomes the session temperature, so the log, summary and share card use it. Away from the hub, or with the switch off, the temperature typed in setup is used. The native `MocreoHub` plugin only allows private-network addresses (10/8, 172.16/12, 192.168/16, 169.254/16, .local). Info.plist has `NSLocalNetworkUsageDescription` and `NSAppTransportSecurity` → `NSAllowsLocalNetworking`. The portal password is kept in this phone's settings and is blanked in exported backups. Brad's hub: H1, firmware 2.0.7, sensors ST5 ···532E00 (sauna) and ST5 ···565E00 (plunge, offline on 12 Dec 2026).

**Session settings.** A gear button beside the temperature chip on the plunge, sauna and contrast screen opens a panel without pausing the timer: the temperature for the current half (a slider, or the live sensor reading with a switch to turn the sensor off), coaching style, voice cues for this session, the music for the current half (including My own music and Off), and music volume. Changes apply at once and are saved, except voice cues, which last for the session.

**Volume.** Settings and the session panel have Music volume and Narrator volume sliders. iOS ignores `<audio>.volume`, so in the iPhone app (detected by testing whether a volume write sticks) the shared music element and the narrator element are each routed once through `createMediaElementSource` into their own gain node, and all levels, fades and voice ducking go through those gains. Browsers where `volume` works keep using it. Before build 53 the music slider only affected the synthesized cold beds on iPhone, not the recorded heat tracks.

**Afterburn.** An original EDM track (124 BPM, A minor, about 2:08) rendered by `scripts/make-afterburn.py` with numpy and ffmpeg: no samples, so PlungeTX owns it. One fixed gain to about −17.5 LUFS (not loudnorm's dynamic mode, which rode the level), last two bars crossfaded into the first for a seamless loop. Offered for sauna, plunge and both halves of contrast.

**Guideline 4.2.** Besides HealthKit, the shell has a local notification when a plunge, sauna, or contrast timer ends in the background, a playback audio session so coach audio can continue with the screen locked, haptics on phase changes and the finish, the screen kept awake during a session, and an app icon and splash from the PlungeTX mark. The web view extends under the status bar so the existing safe-area padding covers the Dynamic Island.

**watchOS.** `ios/App/Watch/` is a SwiftUI Apple Watch app (target `PlungeTXWatch`, bundle `com.plungetx.app.watchkitapp`, watchOS 10+) embedded in the iPhone app under `Watch/`. When a plunge, sauna, or contrast session starts on an iPhone with iOS 17+, `HealthHeart.watchStart` calls `startWatchApp(with:)`, which opens PlungeTX on the paired watch and starts an `HKWorkoutSession` (activity type Other, indoor). The watch measures heart rate every few seconds, mirrors the session to the iPhone (`startMirroringToCompanionDevice`), and sends each reading as `{bpm, t}`. The iPhone's `MirrorReceiver` turns those into the same `sample` events the timer already listens to, so the big BPM updates live. When the iPhone session ends, `watchStop` sends `end` and the watch ends and saves the workout (Activity rings). The watch shows elapsed time, BPM, and an End button, and can start a workout on its own. Without a watch, or on iOS 16, the app falls back to reading Apple Health as before. Both the iPhone and watch now request workout write access, which is why `NSHealthUpdateUsageDescription` describes saving workouts.

## Listing decisions

| Field | Decision |
| --- | --- |
| Name | PlungeTX: Plunge & Sauna Timer (30 characters) |
| Subtitle | Guided plunge, sauna & breath (29 characters) |
| Category | Health & Fitness |
| Price | Free |
| Age rating | 12+ |
| Privacy policy | https://plungetx.com/app/privacy/ |

12+ is for infrequent mild profanity. Savage mode is off unless someone turns it on. It uses harsh coaching and the words “damn” and “hell.” It does not use slurs or sexual content. The selector says “Brutal language. Not for kids.” Do not mark the app 4+.

The same privacy page is also at https://prodecapublishing.github.io/plungetx-app/privacy/ . It says PlungeTX collects nothing: no account, no ads, history and heart rate stay on the device.

## Status

Done:

- [x] Apple Developer Program approved (10 Dec 2026).
- [x] App ID `com.plungetx.app` registered, explicit, HealthKit on (12 Dec 2026).
- [x] App Store Connect app created, Apple ID `6846508018` (12 Dec 2026).
- [x] API team access approved; team key PlungeTX CI created (12 Dec 2026). The `.p8` is only on the assistant computer.
- [x] Capacitor shell, bundled audio, native notification, background audio, haptics, keep-awake, icon, splash (12 Dec 2026).
- [x] HealthKit heart rate on the timer and on the session summary, stored with History (12 Dec 2026).
- [x] Unsigned simulator build passed on GitHub Actions (12 Dec 2026).
- [x] Pages publishes only the web app. github.io and plungetx.com/app both serve the web-safe heart-rate hint (12 Dec 2026).

Left:

- [x] Repo secrets `ASC_KEY_ID` (`Q35P64G6W5`, Admin), `ASC_ISSUER_ID`, and `ASC_KEY_P8` are set (12 Dec 2026). The `.p8` itself is not in the repo.
- [x] TestFlight upload succeeded on 12 Dec 2026. Build number 24. Run: https://github.com/prodecapublishing/plungetx-app/actions/runs/49026972885 . The job printed `Signed IPA contains com.apple.developer.healthkit`, `Embedded profile contains com.apple.developer.healthkit`, the three heat-track paths, and `UPLOAD SUCCEEDED`. Build 23 had the signature check. Builds 15 and 17 installed without the HealthKit entitlement. The signed job is manual-only again.
- [ ] Apple Watch companion: first signed upload registers `com.plungetx.app.watchkitapp`. Then test with a watch: start a sauna on the iPhone, confirm PlungeTX opens on the watch and the BPM under the timer updates every few seconds, end on the iPhone and confirm the watch workout ends and appears in Fitness.
- [ ] Install build 24 on a phone and run a plunge, a sauna, and a contrast session. Check heart rate with a watch and without one, the three heat tracks, and My own music with Spotify or Apple Music already playing.
- [ ] Add App Store screenshots (6.7-inch and 6.1-inch iPhone, and iPad if the binary supports it).
- [ ] Finish the age-rating questionnaire as 12+ and submit for review.
- [ ] If the app will be sold in the EU, complete trader status in App Store Connect. A free app distributed in the EU still needs it.
