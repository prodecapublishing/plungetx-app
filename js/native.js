/** Native shell hooks. On the website every call does nothing. */

function bridge() {
  const cap = window.Capacitor;
  if (!cap || typeof cap.isNativePlatform !== 'function' || !cap.isNativePlatform()) return null;
  return cap;
}

function plugin(name) {
  const cap = bridge();
  if (!cap || !cap.Plugins) return null;
  try { return cap.Plugins[name] || null; }
  catch (e) { return null; }
}

export function isNative() { return !!bridge(); }

export function haptic(kind) {
  const h = plugin('Haptics');
  if (!h) return;
  const run = kind === 'success' || kind === 'warning'
    ? h.notification({ type: kind === 'success' ? 'SUCCESS' : 'WARNING' })
    : h.impact({ style: kind === 'light' ? 'LIGHT' : kind === 'heavy' ? 'HEAVY' : 'MEDIUM' });
  if (run && run.catch) run.catch(() => {});
}

const NOTE_ID = 4101;

export function cancelEnd() {
  const n = plugin('LocalNotifications');
  if (!n) return;
  const run = n.cancel({ notifications: [{ id: NOTE_ID }] });
  if (run && run.catch) run.catch(() => {});
}

export async function scheduleEnd(atMs, body) {
  const n = plugin('LocalNotifications');
  if (!n) return;
  if (!atMs || atMs < Date.now() + 1500) {
    cancelEnd();
    return;
  }
  try {
    let perm = await n.checkPermissions();
    if (!perm || perm.display !== 'granted') perm = await n.requestPermissions();
    if (!perm || perm.display !== 'granted') return;
    await n.cancel({ notifications: [{ id: NOTE_ID }] });
    await n.schedule({
      notifications: [{
        id: NOTE_ID,
        title: 'PlungeTX',
        body: body || 'Time.',
        schedule: { at: new Date(atMs) }
      }]
    });
  } catch (e) { /* the in-app timer still finishes the session */ }
}

export function keepAwake(on) {
  const k = plugin('KeepAwake');
  if (!k) return;
  const run = on ? k.keepAwake() : k.allowSleep();
  if (run && run.catch) run.catch(() => {});
}

export function setStatusBar(darkBackground) {
  const s = plugin('StatusBar');
  if (!s || !s.setStyle) return;
  const run = s.setStyle({ style: darkBackground ? 'LIGHT' : 'DARK' });
  if (run && run.catch) run.catch(() => {});
  if (s.setOverlaysWebView) s.setOverlaysWebView({ overlay: true }).catch(() => {});
}

export async function requestHeart() {
  const h = plugin('HealthHeart');
  if (!h || !h.requestAuthorization) {
    return { granted: false, reason: 'unavailable', message: 'The heart-rate plugin is not available in this build.' };
  }
  try { return await h.requestAuthorization(); }
  catch (e) {
    return { granted: false, reason: 'error', message: (e && e.message) ? e.message : 'Health authorization failed.' };
  }
}

let heartListen = null;

export async function startHeart(startMs, onSample) {
  const h = plugin('HealthHeart');
  if (!h) return false;
  try {
    if (heartListen && heartListen.remove) await heartListen.remove();
    heartListen = await h.addListener('sample', (data) => {
      if (data && data.bpm) onSample({ t: Number(data.t), bpm: Math.round(Number(data.bpm)) });
    });
    await h.start({ start: startMs });
    // Opens PlungeTX on a paired Apple Watch (iOS 17+). Its workout streams a
    // reading every few seconds through the same 'sample' listener.
    if (h.watchStart) h.watchStart().catch(() => {});
    return true;
  } catch (e) {
    return false;
  }
}

export async function stopHeart() {
  if (heartListen && heartListen.remove) {
    try { await heartListen.remove(); } catch (e) {}
  }
  heartListen = null;
  const h = plugin('HealthHeart');
  if (!h) return;
  if (h.watchStop) { try { await h.watchStop(); } catch (e) {} }
  try { await h.stop(); } catch (e) {}
}

export function ownMusicSession(active) {
  const mix = plugin('AudioMix');
  if (!mix) return;
  const run = active ? mix.begin() : mix.end();
  if (run && run.catch) run.catch(() => {});
}

export function duckOthers(on) {
  const mix = plugin('AudioMix');
  if (!mix || !mix.duck) return;
  const run = mix.duck({ on: !!on });
  if (run && run.catch) run.catch(() => {});
}

export async function latestHeart() {
  const h = plugin('HealthHeart');
  if (!h || !h.latest) return null;
  try {
    const res = await h.latest();
    const sample = res && res.sample;
    const bpm = Math.round(Number(sample && sample.bpm));
    const t = Number(sample && sample.t);
    if (!bpm || !t) return null;
    return { bpm, t };
  } catch (e) {
    return null;
  }
}

export async function queryHeart(startMs, endMs) {
  const h = plugin('HealthHeart');
  if (!h) return [];
  try {
    const res = await h.query({ start: startMs, end: endMs });
    return (res && res.samples) || [];
  } catch (e) {
    return [];
  }
}

/** Save a PNG data URL to Photos. Null when the plugin is missing (website, older build). */
export async function savePhoto(dataUrl) {
  const p = plugin('PhotoSave');
  if (!p || !p.saveImage) return null;
  try { return await p.saveImage({ data: dataUrl }); }
  catch (e) { return { saved: false, reason: 'error', message: (e && e.message) || 'Saving failed.' }; }
}

/** One HTTP request to the MOCREO hub on the home network. Null off the iPhone app. */
export async function hubRequest(opts) {
  const p = plugin('MocreoHub');
  if (!p || !p.request) return null;
  try { return await p.request(opts); }
  catch (e) { return { ok: false, message: (e && e.message) || 'The hub did not answer.' }; }
}

/** Open PlungeTX's page in iPhone Settings (Local Network, Photos, and so on). */
export function openAppSettings() {
  const p = plugin('MocreoHub');
  if (p && p.openSettings) p.openSettings().catch(() => {});
}
