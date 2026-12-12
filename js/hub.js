/**
 * MOCREO hub (H1) on the home network. The hub's web portal lists each sensor
 * on /sensors as "<model> SN: <serial> <temp>°F ... Last updated N mins ago".
 * We log in through its form when asked, read that page, and pull out the
 * readings. Works only while the phone is on the same Wi-Fi as the hub.
 */
import { hubRequest } from './native.js';

export function hubBase(host) {
  const clean = String(host || '').trim().replace(/^https?:\/\//i, '').replace(/\/.*$/, '');
  return clean ? 'http://' + clean : '';
}

function textOf(html) {
  try {
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const root = doc.body || doc.documentElement;
    // Join every text node with a space so adjacent cells ("…2E00" and "198.5")
    // never run together the way textContent would.
    const walker = doc.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */);
    const bits = [];
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const tag = n.parentNode && n.parentNode.nodeName;
      if (tag !== 'SCRIPT' && tag !== 'STYLE') bits.push(n.nodeValue);
    }
    return bits.join(' ').replace(/\s+/g, ' ');
  } catch (e) {
    return String(html).replace(/<(script|style)[\s\S]*?<\/\1>/gi, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
  }
}

/** Every sensor on the page: { sn, model, value, unit, tempF, ageMin }. */
export function parseSensors(html) {
  const text = textOf(html);
  const parts = text.split(/SN\s*[:#]\s*/i);
  const out = [];
  for (let i = 1; i < parts.length; i++) {
    const seg = parts[i];
    const sn = (seg.match(/^([0-9A-F]{6,})/i) || [])[1];
    if (!sn) continue;
    const temp = seg.match(/(-?\d{1,3}(?:\.\d+)?)\s*°\s*([FC])\b/i);
    const model = (parts[i - 1].match(/([A-Z]{1,4}\d{1,3}[A-Z]?)\s*$/) || [])[1] || '';
    const age = seg.split(/SN\s*[:#]/i)[0].match(/Last updated\s+(\d+)\s*(sec|min|hour|day)/i);
    let ageMin = null;
    if (age) {
      const n = Number(age[1]);
      const u = age[2].toLowerCase();
      ageMin = u === 'sec' ? 0 : u === 'min' ? n : u === 'hour' ? n * 60 : n * 1440;
    }
    const value = temp ? Number(temp[1]) : null;
    const unit = temp ? temp[2].toUpperCase() : '';
    const tempF = value == null ? null : unit === 'C' ? value * 9 / 5 + 32 : value;
    out.push({ sn: sn.toUpperCase(), model, value, unit, tempF, ageMin });
  }
  return out;
}

function isLoginPage(res) {
  return /type\s*=\s*["']?password/i.test(res.body || '') || /\/login/i.test(res.url || '');
}

// The H1 portal's form posts `user`, `passwd` and `path` to /login (the same
// fields a working Home Assistant setup uses). Anything else the form carries,
// such as a token in a hidden field, is sent along too.
async function login(base, cfg, page) {
  let action = '/login';
  const form = {};
  try {
    const doc = new DOMParser().parseFromString(page.body || '', 'text/html');
    const el = doc.querySelector('form');
    if (el && el.getAttribute('action')) action = el.getAttribute('action');
    doc.querySelectorAll('input[name]').forEach((input) => {
      const type = (input.getAttribute('type') || 'text').toLowerCase();
      const name = input.getAttribute('name');
      if (type === 'password') form[name] = cfg.pass || '';
      else if (type === 'text' || type === 'email') form[name] = cfg.user || 'admin';
      else if (type !== 'submit' && type !== 'button' && type !== 'checkbox') form[name] = input.getAttribute('value') || '';
    });
  } catch (e) { /* use the known fields below */ }
  form.user = cfg.user || 'admin';
  form.passwd = cfg.pass || '';
  if (!form.path) form.path = '/';
  const url = new URL(action, base + '/login').href;
  const res = await hubRequest({ url, method: 'POST', form, user: cfg.user, pass: cfg.pass });
  if (res) res.fields = Object.keys(form);
  return res;
}

function netMessage(res) {
  switch (res.code) {
    case -1009: return 'iPhone is blocking PlungeTX from your home network. Turn on Local Network for PlungeTX in iPhone Settings, then tap Find sensors again.';
    case -1001: return 'The hub did not answer. Check that this phone is on the same Wi-Fi as the hub and that the IP address matches the MOCREO app (Hub Settings → IP Address).';
    case -1003:
    case -1004: return 'Could not reach a hub at that address. Check the IP address in the MOCREO app (Hub Settings → IP Address).';
    default: return (res.message || 'The hub did not answer.') + (res.code ? ` (error ${res.code})` : '');
  }
}

/**
 * Read all sensors. Resolves { ok, sensors, message, diag }.
 * `diag` is a short look at the page when nothing could be read.
 */
export async function readHub(cfg) {
  const base = hubBase(cfg && cfg.host);
  if (!base) return { ok: false, sensors: [], message: 'Enter the hub’s IP address.' };
  const get = () => hubRequest({ url: base + '/sensors', user: cfg.user || 'admin', pass: cfg.pass || '' });
  let res = await get();
  if (!res) return { ok: false, sensors: [], message: 'Hub readings work in the iPhone app.' };
  // iOS fails the first request while its "find devices on your local network"
  // prompt is on screen, so give the person time to tap Allow, then try again.
  if (!res.ok && cfg.retry !== false) {
    await new Promise((done) => setTimeout(done, 4000));
    res = await get();
  }
  if (!res.ok) return { ok: false, sensors: [], message: netMessage(res), blocked: res.code === -1009 };
  if (res.status === 401) return { ok: false, sensors: [], message: 'The hub asked for a different password (HTTP 401). Check the portal password.' };
  let sensors = parseSensors(res.body || '');
  if (!sensors.length && isLoginPage(res)) {
    const done = await login(base, cfg, res);
    if (!done || !done.ok) return { ok: false, sensors: [], message: (done && done.message) || 'Could not log in to the hub.' };
    sensors = parseSensors(done.body || '');
    if (!sensors.length) {
      res = await get();
      if (!res || !res.ok) return { ok: false, sensors: [], message: (res && res.message) || 'The hub did not answer after login.' };
      sensors = parseSensors(res.body || '');
    }
    if (!sensors.length && isLoginPage(res)) {
      const said = textOf(done.body || '').trim().slice(0, 120);
      const where = String(done.url || '').replace(/^https?:\/\/[^/]+/, '') || '/';
      return {
        ok: false,
        sensors: [],
        message: 'The hub did not accept that login. Check the portal password (the default is “password”).',
        diag: `login HTTP ${done.status} → ${where}; sent ${(done.fields || []).join(', ')}${said ? '; hub said: ' + said : ''}`
      };
    }
  }
  if (!sensors.length) {
    const text = textOf(res.body || '').trim().slice(0, 240);
    return { ok: false, sensors, message: 'Reached the hub but found no sensor readings.', diag: `HTTP ${res.status} · ${text}` };
  }
  return { ok: true, sensors };
}
