/** Heart-rate stats and the session trend chart. Samples stay on the device. */

export function mergeSamples(live, extra) {
  const all = [];
  const seen = new Set();
  [...(live || []), ...(extra || [])].forEach((sample) => {
    const bpm = Math.round(Number(sample && sample.bpm));
    const t = Number(sample && sample.t);
    if (!bpm || bpm < 25 || bpm > 230 || !t) return;
    const key = Math.round(t / 1000) + ':' + bpm;
    if (seen.has(key)) return;
    seen.add(key);
    all.push({ t, bpm });
  });
  all.sort((a, b) => a.t - b.t);
  return all;
}

function downsample(samples, max) {
  if (samples.length <= max) return samples;
  const out = [];
  const bucket = samples.length / max;
  for (let i = 0; i < max; i++) {
    const slice = samples.slice(Math.floor(i * bucket), Math.floor((i + 1) * bucket));
    if (!slice.length) continue;
    const bpm = Math.round(slice.reduce((sum, s) => sum + s.bpm, 0) / slice.length);
    const t = slice[Math.floor(slice.length / 2)].t;
    out.push({ t, bpm });
  }
  return out;
}

export function summarizeHr(samples, phases, ended) {
  const clean = mergeSamples(samples, []);
  if (!clean.length) return null;
  const bpms = clean.map((s) => s.bpm);
  const closed = (phases || [])
    .filter((p) => p && (p.k === 'h' || p.k === 'c') && p.start)
    .map((p) => ({ k: p.k, start: p.start, end: p.end || ended }));
  return {
    avg: Math.round(bpms.reduce((sum, n) => sum + n, 0) / bpms.length),
    min: Math.min(...bpms),
    max: Math.max(...bpms),
    samples: downsample(clean, 200),
    phases: closed
  };
}

export function hrShareLine(hr) {
  if (!hr || !hr.samples || !hr.samples.length) return '';
  return `Heart rate ${hr.min}–${hr.max} bpm, average ${hr.avg}.`;
}

/** SVG trend of BPM across the session. Empty when there is nothing to draw. */
export function chartSvg(entry) {
  const hr = entry && entry.hr;
  if (!hr || !hr.samples || hr.samples.length < 2) return '';
  const samples = hr.samples;
  const t0 = entry.started || samples[0].t;
  const t1 = Math.max(entry.ended || entry.t || samples[samples.length - 1].t, samples[samples.length - 1].t);
  const span = Math.max(1000, t1 - t0);
  const pad = Math.max(6, Math.round((hr.max - hr.min) * 0.2));
  const yMin = Math.max(30, hr.min - pad);
  const yMax = hr.max + pad;
  const W = 320;
  const H = 156;
  const L = 32;
  const R = 10;
  const T = 12;
  const B = 22;
  const xOf = (t) => L + ((t - t0) / span) * (W - L - R);
  const yOf = (bpm) => T + (1 - (bpm - yMin) / (yMax - yMin)) * (H - T - B);
  const bands = (hr.phases || []).map((phase) => {
    if (phase.k !== 'h' && phase.k !== 'c') return '';
    const x1 = xOf(phase.start);
    const x2 = xOf(phase.end || t1);
    const fill = phase.k === 'h' ? 'rgba(224,138,60,0.28)' : 'rgba(18,143,163,0.30)';
    return `<rect x="${x1.toFixed(1)}" y="${T}" width="${Math.max(0, x2 - x1).toFixed(1)}" height="${H - T - B}" fill="${fill}"/>`;
  }).join('');
  const points = samples.map((s) => `${xOf(s.t).toFixed(1)},${yOf(s.bpm).toFixed(1)}`).join(' ');
  const avgY = yOf(hr.avg).toFixed(1);
  const label = `Heart rate from ${hr.min} to ${hr.max} beats per minute`;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}">
    ${bands}
    <line x1="${L}" y1="${avgY}" x2="${W - R}" y2="${avgY}" stroke="rgba(12,49,64,0.35)" stroke-dasharray="4 4"/>
    <polyline fill="none" stroke="#0e3c4c" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="${points}"/>
    <text x="4" y="${yOf(hr.max).toFixed(1)}" fill="#5d7e88" font-size="11">${hr.max}</text>
    <text x="4" y="${(yOf(hr.min) + 4).toFixed(1)}" fill="#5d7e88" font-size="11">${hr.min}</text>
  </svg>`;
}
