# PlungeTX agent notes

Read [docs/ios-release.md](docs/ios-release.md) before any iOS, signing, or App Store work. It is the source of truth for the Apple account, secrets, and ship steps. Store copy is in [docs/app-store-listing.md](docs/app-store-listing.md).

PlungeTX is a phone coach for breathing, cold plunges, sauna, and contrast. This repo is the static web app plus a Capacitor iOS wrapper and a SwiftUI Apple Watch companion (`ios/App/Watch/`, bundle `com.plungetx.app.watchkitapp`) that streams live heart rate to the timer. The app is free. Bundle ID `com.plungetx.app`. Team ID `S7AR9S7F9C` (BLAMB INVESTMENTS LLC), hardcoded in the Xcode project. Do not add an `APPLE_TEAM_ID` secret.

## Layout

- Web app at the repo root: `index.html`, `css/`, `js/`, `audio/`, `sw.js`. No bundler. Local storage keys are `ptx_*`.
- `ios/` is the Capacitor shell. `scripts/stage-www.mjs` copies the site into `www/`; `npm run ios:sync` (Node 24) copies that into the Xcode app. The service worker is not registered inside the native shell.
- `docs/` holds the release record and the store listing. Do not copy `ios/`, `docs/`, `scripts/`, or package files into the marketing repo.
- GitHub Pages publishes the web app only.

## Build and test

Serve the site with `python3 -m http.server 5173` and open http://localhost:5173/ . A narrow window (about 390×844) matches the phone layout. `npm run stage` only copies files; it does not compile.

Pushes to `main` and pull requests into `main` run the unsigned iOS simulator job, so Swift changes are compile-checked before merge. That job checks that HealthKit signing is still wired. It does not upload.

## Web sync

https://plungetx.com/app/ is this site copied into `app/` in [prodecapublishing/PlungeTX](https://github.com/prodecapublishing/PlungeTX). After a web-safe change, copy the HTML, CSS, and JS there too. Leave that repo’s marketing pages and `CNAME` alone. The heart-rate control stays hidden on the web (`hidden` in the HTML, and the script shows it only when Capacitor reports a native app). A browser should say heart rate is available in the iPhone app.

## Release

Merge to `main`. The user then runs Actions → iOS → Run workflow on `main`. The TestFlight job does not run on push. The build number is that workflow’s run number. Do not start the upload yourself unless the user asked for this build.

Do not modify the signing, export, or entitlement-gate steps in `.github/workflows/ios.yml` unless an upload fails. Those steps archive and export with manual distribution signing and fail the job unless both the signature and the embedded profile contain `com.apple.developer.healthkit`.

Never commit secrets, an `.p8`, or a `.p12`. API key material lives only in GitHub Actions secrets.

Keep `NSHealthShareUsageDescription` and `NSHealthUpdateUsageDescription` in `ios/App/App/Info.plist`. Keep the HealthKit entitlement in `ios/App/App/App.entitlements` (`com.apple.developer.healthkit` true, and `healthkit.access` an empty array). The app reads heart rate; the watch companion saves each session as a workout. Keep `ios/App/Watch/Watch.entitlements` HealthKit-on as well.

## MOCREO hub

`js/hub.js` reads sauna and plunge temperatures from a MOCREO H1 hub's local web portal through the native `MocreoHub` plugin (home-network addresses only). Parsing joins text nodes with spaces; keep it that way or serial numbers swallow the temperature digits. Keep `js/native.js`, `js/heart.js` and `js/hub.js` in the `sw.js` shell list.

## Audio

The third voice is shown as “Baritone (British)”. Its folder and setting id stay `john-rhys-davies` for saved settings, but never show that name in the UI, the store listing or marketing.


Heat tracks are local MP3s. Play them with one shared audio element. Set levels with `setLevel` in `js/audio.js`, never `el.volume` directly: iOS ignores `el.volume`, so there the element is routed through a gain node. Do not decode a whole file into a PCM buffer. Preview and the session must use that same player: Start, leaving setup, or changing tracks stops the preview first so a track cannot play twice. Cold beds are oscillators. “My own music” plays no PlungeTX track.
