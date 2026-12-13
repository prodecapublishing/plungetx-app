# App Store listing

Proposed copy for the first PlungeTX iOS release. The app is free.

## Identity

| Field | Value |
| --- | --- |
| Bundle ID | `com.plungetx.app` |
| Team | BLAMB INVESTMENTS LLC (`S7AR9S7F9C`) |
| Apple ID | `6846508018` |
| SKU | `plungetx-ios` |
| Name | PlungeTX: Plunge & Sauna Timer |
| Subtitle | Guided plunge, sauna & breath |
| Category | Health & Fitness |
| Secondary category | none |
| Price | Free |
| Age rating | Set by the questionnaire (infrequent mild profanity); Apple's 2025 categories replaced 12+ |

The name is 30 characters. The subtitle is 29.

## Age rating

Answer the questionnaire as **infrequent mild profanity**, everything else none; the questionnaire assigns the rating. Savage mode, which is off unless someone turns it on, uses harsh coaching and the words “damn” and “hell.” It does not use slurs or sexual content. The in-app selector says “Brutal language. Not for kids.” Do not mark the app 4+.

Unrestricted web access: no. The app is bundled and does not browse the web, except the Houston rental link in Settings, which opens Safari.

## Description

PlungeTX coaches the session you are actually in: breathing, a cold plunge, a sauna, or hot and cold contrast.

A recorded voice counts you in, marks the time, and closes the session. Pick Harper, George, or Baritone (British). Coaching can be calm, hard, or savage. Choose a music bed, including Afterburn, an original EDM track, or keep your own Spotify or Apple Music playing underneath. Change the temperature, coach, music, and narrator and music volume mid-session without stopping the timer.

With Apple Watch, PlungeTX opens on your wrist when a session starts and streams your heart rate to the timer every few seconds. Each session is saved as a workout in Apple Health. Afterward you get the duration, the average, the high, the low, and a trend across the session, with contrast marking the hot and cold stretches.

Have MOCREO temperature sensors? PlungeTX can read your sauna and plunge temperatures from the MOCREO hub on your home Wi-Fi, show them live, and log them.

History, awards, and heart rate stay on your iPhone. PlungeTX does not collect them.

## Keywords

cold plunge,sauna,contrast,breathwork,timer,heart rate,ice bath,recovery,coach,apple watch,EDM

Comma-separated, 100 characters max; this list is 94. No trademarked names other than Apple Watch, which the app supports.

## Promotional text

Free coach for breathing, cold plunges, sauna, and contrast. Live Apple Watch heart rate and sensor temperatures, kept on your iPhone.

## What’s new (1.0)

First release. Guided breathing, cold plunge, sauna, and contrast with three recorded voices, an Apple Watch companion for live heart rate, and optional MOCREO sensor temperatures.

## Privacy nutrition label

Data collected: **Data Not Collected**.

Heart rate is read from Apple Health and stored only in the app’s history on the device. With Apple Watch, each session is saved to Apple Health as a workout. Sensor temperatures are read from the person's own MOCREO hub on their local network. Nothing is transmitted to us or used for advertising or tracking.

Privacy policy URL: `https://plungetx.com/app/privacy/`

The same page is in this repo at `privacy/index.html`, so it is also at `https://prodecapublishing.github.io/plungetx-app/privacy/`.

## Review notes

The app is a session coach, not an account-based service. No login.

Heart rate: allow Health access. With a paired Apple Watch (iOS 17+, watchOS 10+), starting a plunge, sauna, or contrast session opens PlungeTX on the watch, which runs a workout and streams heart rate to the iPhone timer; the workout is saved to Health when the session ends. Without a watch, sessions still run and the summary shows duration only.

Sensor temperatures (Settings → Sauna & plunge sensors) need a MOCREO hub on the same Wi-Fi, so they cannot be shown during review; the switch is off by default and the app uses the typed temperature. Local network access is used only for that hub.

Savage coaching is optional and labeled. Sample line: “Stay in and finish, damn it.”

Background audio is the session voice and music. The local notification is the timer ending while the app is in the background. Save image writes the share card to Photos (add-only).

## Support and marketing URLs

- Support: `https://plungetx.com/` (App Store Connect requires a web URL, not mailto)
- Marketing: `https://plungetx.com/`

## Screenshots

In `docs/app-store/screenshots/`: iPhone 6.9" (1320 × 2868) `iphone69-*.png` and iPad 13" (2064 × 2752) `ipad13-*.png`, five each: home, live sauna with heart rate and sensor temperature, plunge setup, results, contrast summary. Rendered from the app with sample history.
