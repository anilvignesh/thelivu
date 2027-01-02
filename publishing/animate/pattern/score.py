"""Music for the simple reel: python3 score.py out_dir [voice.wav]. Reads out_dir/timing.json, writes out_dir/mix.wav at -14 LUFS.

Recorded instruments through FluidSynth and the MuseScore General soundfont (MIT). One arrangement that stretches to the five screens:
a pulse, a climb to the number, a drum hit when the lights go out, plucked strings for the document, piano for people, then the Thelivu sound."""
import json
import re
import subprocess
import sys
from pathlib import Path

import mido
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

SR, SF = 48000, "/usr/share/sounds/sf3/MuseScore_General_Full.sf3"
out = Path(sys.argv[1])
d = json.loads((out / "timing.json").read_text())
S, W, N = d["screens"], d["w"], int(d["dur"] * SR)
rng = np.random.default_rng(5)
PROG = dict(piano=0, cello=42, bass=43, trem=44, pluck=45, slow=49, drum=116, hits=116, hitpiano=0)
GAIN = dict(piano=.9, cello=.75, bass=.9, trem=.5, pluck=.9, slow=.55, drum=.8, hits=1.5, hitpiano=1.0)
ev = {k: [] for k in PROG}
CHORDS = [(38, 50, 53, 57), (34, 50, 53, 58), (41, 48, 53, 57), (36, 48, 52, 55)]


def note(s, t, dur, p, v):
    ev[s].append((max(0, t + rng.normal(0, .005)), dur, p, int(np.clip(v, 1, 120))))


def pulse(a, b, level):
    n = max(8, 8 * round((b - a) / (8 * .3)))           # whole bars, stretched to the screen
    step = (b - a) / n
    for k in range(n):
        c, accent = CHORDS[k // 8 % 4], k % 8 in (0, 3, 6)
        p = [c[0] + 12, c[0] + 12, c[2], c[0] + 12, c[1], c[0] + 12, c[2], c[3]][k % 8]
        t = a + k * step
        note("pluck", t, step, p + 12, 48 + 10 * level + 12 * accent)
        if level:
            note("cello", t, step * .6, p, 44 + 12 * level + 14 * accent)
            if accent:
                note("drum", t, .5, 38, 40 + 14 * level)
        if k % 8 == 0:
            note("bass", t, step * 4, c[0], 60 + 8 * level)


def slam(t, v):
    note("hits", t, 2, 36, v), note("hits", t, 2, 31, v), note("hitpiano", t, 3, 26, v - 10), note("hitpiano", t, 3, 38, v - 10)


h, n, doc, pe, c = (S[k] for k in ("hook", "number", "document", "people", "close"))
cue = next((w[1] for w in W["number"] if w[0] == d["number"].get("cue")), W["number"][0][1]) + .1
slam(.3, 88)
pulse(.35, n[0], 0)
pulse(n[0], cue - 1.3, 1)
for i in range(7):
    for p in (50 + i // 2, 57 + i // 2, 62 + i // 2):
        note("trem", cue - 1.3 + i * .15, .16, p, 34 + 9 * i)
slam(cue, 114)
pulse(cue + .1, n[1], 2)
pulse(doc[0], pe[0], 1)
step = (pe[1] - pe[0]) / 16
for i in range(16):
    k = [(41, 53, 57, 60, 65), (46, 53, 58, 62, 65), (36, 52, 55, 60, 64), (41, 53, 57, 60, 65)][i // 4]
    note("piano", pe[0] + i * step, 1.4, k[1 + i % 4], 54)
    if i % 4 == 0:
        note("bass", pe[0] + i * step, step * 4, k[0], 44)
        for p in k[1:4]:
            note("slow", pe[0] + i * step, step * 4, p, 48)
t, b = c[0] + .05, .34                                     # the Thelivu sound: two notes, an empty beat, the hit as the name lights
note("piano", t, 1.2, 62, 84), note("piano", t + b, 1.2, 69, 84)
for p, v in ((74, 100), (50, 92), (38, 90)):
    note("piano", t + 3 * b, 2.8, p, v)
note("hits", t + 3 * b, 2, 36, 100)
for p in (50, 57, 62, 66):
    note("slow", t + 3 * b, 1.9, p, 58)


def render(name):
    m, tr = mido.MidiFile(ticks_per_beat=960), mido.MidiTrack()
    m.tracks.append(tr)
    tr.append(mido.Message("program_change", program=PROG[name]))
    at = 0
    for t, on, p, v in sorted([(a, 1, p, v) for a, _, p, v in ev[name]] + [(a + x, 0, p, 0) for a, x, p, _ in ev[name]]):
        k = int(t * 1920)
        tr.append(mido.Message("note_on" if on else "note_off", note=p, velocity=v, time=k - at))
        at = k
    f = out / f"_{name}"
    m.save(f"{f}.mid")
    subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.7", "-r", str(SR), "-F", f"{f}.wav", SF, f"{f}.mid"], check=True, capture_output=True)
    x = wavfile.read(f"{f}.wav")[1][:N] / 32768
    Path(f"{f}.mid").unlink(), Path(f"{f}.wav").unlink()
    return np.pad(x, ((0, N - len(x)), (0, 0)))


mix = sum(render(k) * GAIN[k] for k in PROG if ev[k])
room = rng.standard_normal((int(1.6 * SR), 2)) * np.exp(-np.arange(int(1.6 * SR)) / SR * 4)[:, None]
room = sosfilt(butter(2, [200, 5000], "band", fs=SR, output="sos"), room, axis=0)
room /= np.sqrt((room ** 2).sum(0))
mix = mix + .25 * np.stack([fftconvolve(mix[:, i], room[:, i])[:N] for i in (0, 1)], 1)
for a, z in ((cue - .22, cue - .01), (t + 2 * b - .02, t + 3 * b - .01)):      # the held breath before each hit
    i, j = int(a * SR), int(z * SR)
    mix[i:j] *= np.linspace(1, 0, j - i)[:, None] ** 2
if len(sys.argv) > 2:
    v = wavfile.read(sys.argv[2])[1][:N] / 32768
    v = np.pad(v, (0, N - len(v)))
    e = np.clip(np.sqrt(np.maximum(0, sosfilt(butter(1, 5, "low", fs=SR, output="sos"), v ** 2))) / .09, 0, 1)[:, None]
    mix = mix / abs(mix).max() * .5 * (1 - .6 * e) + v[:, None]
mix *= np.minimum(1, (N - np.arange(N)) / SR / .8)[:, None]
wavfile.write(out / "_raw.wav", SR, (mix / abs(mix).max() * .9 * 32767).astype(np.int16))


def loud(f):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])


g = -14 - loud(out / "_raw.wav")
for _ in range(4):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "_raw.wav"), "-af",
                    f"volume={g}dB,aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=0,aresample=48000", str(out / "mix.wav")], check=True)
    g += -14 - loud(out / "mix.wav")
(out / "_raw.wav").unlink()
print("loudness", loud(out / "mix.wav"))
