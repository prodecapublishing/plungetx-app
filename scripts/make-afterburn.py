#!/usr/bin/env python3
"""Render "Afterburn", an original 124 BPM EDM loop for PlungeTX.

Everything is synthesized here (no samples), so the track is ours to ship.
Output: audio/music/afterburn.mp3 (44.1 kHz stereo, 128 kbps, about -17 LUFS,
end crossfaded into the start so it loops without a click).

    python3 scripts/make-afterburn.py
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
BPM = 124
BEAT = 60 / BPM
BAR = 4 * BEAT
RNG = np.random.default_rng(124)
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "audio/music/afterburn.mp3"

# A minor: Am - F - C - G, one chord per bar.
PROG = [[57, 60, 64], [53, 57, 60], [48, 55, 60], [55, 59, 62]]
BASS = [45, 41, 48, 43]
ARP = [[69, 72, 76, 81], [65, 69, 72, 77], [67, 72, 76, 79], [67, 71, 74, 79]]

# Sections in bars: (name, bars)
FORM = [("intro", 8), ("build", 8), ("drop", 16), ("break", 8), ("rise", 4), ("drop2", 16), ("outro", 8)]
TOTAL_BARS = sum(b for _, b in FORM)
N = int(TOTAL_BARS * BAR * SR)


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def lp(x, hz, order=2):
    return sosfilt(butter(order, hz, "low", fs=SR, output="sos"), x)


def hp(x, hz, order=2):
    return sosfilt(butter(order, hz, "high", fs=SR, output="sos"), x)


def bp(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)


def place(buf, sound, t, gain=1.0):
    i = int(t * SR)
    if i >= len(buf):
        return
    end = min(len(buf), i + len(sound))
    buf[i:end] += sound[: end - i] * gain


def env(n, attack, decay_tau):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay_tau)


def kick():
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    freq = 48 + 110 * np.exp(-t / 0.035)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    body = np.sin(phase) * np.exp(-t / 0.18)
    click = hp(RNG.standard_normal(n), 3000) * np.exp(-t / 0.004) * 0.25
    return np.tanh((body + click) * 1.6) * 0.9


def clap():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    noise = bp(RNG.standard_normal(n), 900, 5000)
    bursts = np.zeros(n)
    for d in (0.0, 0.011, 0.022):
        bursts += np.exp(-np.clip(t - d, 0, None) / 0.008) * (t >= d)
    tail = np.exp(-t / 0.11) * 0.5
    return noise * (bursts + tail) * 0.35


def hat(open_=False):
    n = int((0.22 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    noise = hp(RNG.standard_normal(n), 7000)
    return noise * np.exp(-t / (0.07 if open_ else 0.015)) * (0.16 if open_ else 0.09)


def supersaw(freqs, n, detune=0.18, voices=7):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for v in range(voices):
            cents = (v - (voices - 1) / 2) / ((voices - 1) / 2) * detune * 100
            fv = f * 2 ** (cents / 1200)
            ph = RNG.random()
            out += 2 * ((fv * t + ph) % 1.0) - 1
    return out / (len(freqs) * voices)


def pluck(freq, n):
    t = np.arange(n) / SR
    saw = 2 * ((freq * t) % 1.0) - 1
    sq = np.sign(np.sin(2 * np.pi * freq * 2 * t)) * 0.3
    return lp((saw + sq) * np.exp(-t / 0.09), 4200) * 0.5


def bass_note(freq, n):
    t = np.arange(n) / SR
    sub = np.sin(2 * np.pi * freq * t)
    saw = lp(2 * ((freq * t) % 1.0) - 1, 700)
    return (sub * 0.8 + saw * 0.35) * env(n, 0.004, 0.16)


def section_of(bar):
    b = 0
    for name, length in FORM:
        if bar < b + length:
            return name, bar - b, length
        b += length
    return "outro", 0, 1


def main():
    drums = np.zeros(N)
    bass = np.zeros(N)
    pads = np.zeros(N)
    arp = np.zeros(N)
    fx = np.zeros(N)
    duck = np.ones(N)  # sidechain envelope driven by the kick

    k, c = kick(), clap()
    hats_closed, hats_open = hat(), hat(True)
    duck_shape = 1 - 0.65 * np.exp(-np.arange(int(BEAT * SR)) / SR / 0.11)

    for bar in range(TOTAL_BARS):
        name, pos, length = section_of(bar)
        t0 = bar * BAR
        chord = PROG[bar % 4]
        drop = name in ("drop", "drop2")
        has_kick = drop or name in ("build", "outro") or (name == "intro" and pos >= 2)

        # Pads: whole bar, quieter in the intro, filtered in the break.
        n = int(BAR * SR)
        saw = supersaw([mtof(m) for m in chord] + [mtof(chord[0] - 12)], n)
        cutoff = {"intro": 1600 + 250 * pos, "build": 2200, "break": 1400, "rise": 1400 + 600 * pos, "outro": 1800 - 150 * pos}.get(name, 5200)
        level = {"intro": 1.1, "break": 1.4, "rise": 1.2}.get(name, 0.75)
        pad = lp(saw, cutoff) * env(n, 0.04, 9.0) * level
        place(pads, pad, t0)

        for beat in range(4):
            tb = t0 + beat * BEAT
            if has_kick:
                place(drums, k, tb)
                i = int(tb * SR)
                end = min(N, i + len(duck_shape))
                duck[i:end] = np.minimum(duck[i:end], duck_shape[: end - i])
            if drop or name == "build":
                if beat in (1, 3):
                    place(drums, c, tb, 0.9 if drop else 0.6)
            place(drums, hats_open, tb + BEAT / 2, 1.0 if drop else 0.6)
            if drop:
                for s in (0.25, 0.75):
                    place(drums, hats_closed, tb + s * BEAT)
            # Offbeat bass in builds and drops.
            if drop or (name == "build" and pos >= 4):
                note = BASS[bar % 4]
                place(bass, bass_note(mtof(note), int(BEAT * 0.48 * SR)), tb + BEAT / 2)

        # Sixteenth-note arp in drops and the break.
        if drop or name in ("break", "rise"):
            notes = ARP[bar % 4]
            for step in range(16):
                f = mtof(notes[step % 4] + (12 if (step // 4) % 2 and drop else 0))
                place(arp, pluck(f, int(BEAT / 4 * SR * 1.6)), t0 + step * BEAT / 4, 0.55 if drop else 1.3)

        # Noise riser and snare roll into each drop.
        if name == "rise" or (name == "build" and pos >= 6):
            n = int(BAR * SR)
            prog_ = (pos + np.arange(n) / n) / length
            riser = hp(RNG.standard_normal(n), 500 + 6000 * prog_.mean()) * prog_ ** 2 * 0.22
            place(fx, riser, t0)
            hits = 8 if pos < length - 1 else 16
            for h in range(hits):
                place(fx, c, t0 + h * BAR / hits, 0.25 + 0.5 * (pos + h / hits) / length)

    # Simple stereo: pads and arp wide, drums and bass centred.
    pads_l = pads * duck
    pads_r = np.roll(pads, int(0.012 * SR)) * duck
    arp_l = arp * duck
    arp_r = np.roll(arp, int(BEAT / 8 * SR)) * 0.8 * duck  # ping-pong echo
    arp_l += np.roll(arp, int(BEAT * 3 / 4 * SR)) * 0.3 * duck
    centre = drums + bass * duck * 0.9 + fx
    left = centre + pads_l + arp_l
    right = centre + pads_r + arp_r

    # Room: a little short reverb from a decaying noise impulse.
    ir_n = int(1.2 * SR)
    ir = RNG.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR / 0.35)
    ir /= np.sqrt(np.sum(ir ** 2))
    from scipy.signal import fftconvolve
    wet_l = fftconvolve(pads_l + arp_l + drums * 0.15, ir)[:N] * 0.18
    wet_r = fftconvolve(pads_r + arp_r + drums * 0.15, ir[::-1].copy())[:N] * 0.18
    left += wet_l
    right += wet_r

    mix = np.stack([left, right], axis=1)
    mix = np.tanh(mix * 1.2) / np.tanh(1.2)  # gentle glue

    # Crossfade the last two bars into the first two so the loop is seamless.
    xf = int(2 * BAR * SR)
    fade = np.linspace(0, 1, xf)[:, None]
    mix[:xf] = mix[:xf] * fade + mix[-xf:] * (1 - fade)
    mix = mix[:-xf]

    mix /= np.max(np.abs(mix)) + 1e-9
    pcm = (mix * 0.89 * 32767).astype(np.int16)
    wav = OUT.with_suffix(".wav")
    import wave
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # One fixed gain for the whole track (loudnorm's dynamic mode rides the
    # level and would make the drop spike and the loop seam jump).
    report = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr
    integrated = float([ln for ln in report.splitlines() if ln.strip().startswith("I:")][-1].split()[1])
    gain_db = -17.0 - integrated
    subprocess.check_call([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(wav),
        "-af", f"volume={gain_db:.2f}dB,alimiter=limit=0.84:level=false",
        "-ar", "44100", "-ac", "2", "-codec:a", "libmp3lame", "-b:a", "128k",
        "-metadata", "title=Afterburn", "-metadata", "artist=PlungeTX",
        str(OUT),
    ])
    wav.unlink()
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(pcm) / SR:.1f} s)")


if __name__ == "__main__":
    sys.exit(main())
