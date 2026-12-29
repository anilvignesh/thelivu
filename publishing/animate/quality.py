"""Sound and pacing gate for a rendered animate reel. Any problem returned here stops the reel (worker._render_steps).

The checks live in the repo and not in tools/review.mjs because the VM renders with its own checkout of the toolchain (~/animate),
which the hourly auto-update does not touch. Sound is measured here from the files the renderer leaves behind; pacing reads the
numbers review.mjs already prints, and a review that did not print them counts as a failure, never as a pass.

The limits are set to catch a broken reel, not an imperfect one: export.mjs masters to -14 LUFS with the score 12 dB under the voice,
and a stretch of 3 to 5 seconds without movement is still only a warning in the review text.
"""
import json
import math
import re
import subprocess
from array import array
from pathlib import Path

LOUD_MIN, LOUD_MAX = -18.0, -10.0     # integrated LUFS of the delivered file (target -14)
PEAK_MAX = 0.0                        # dBTP; above this it clips on a phone
LINE_FLOOR = -40.0                    # a spoken line quieter than this is an empty or broken take
LINE_DROP = 12.0                      # dB a line may sit under the middle line before it reads as a fault
VOICE_OVER_MUSIC = 6.0                # dB the voice must keep over the score, before ducking
VOICE_GAP_MAX = 2.0                   # seconds of silence between the first and the last word (build_piece caps a pause at 1 s)
WPS_MIN = 1.3                         # slower than this, the take ran on after the words
DEAD_MAX = 5.0                        # seconds with nothing new on screen while the story is being told
REEL_SECONDS = (35, 90)               # the writer aims for 60 to 70
_SR = 8000


def _pcm(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(_SR), "-f", "s16le", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"could not decode {Path(path).name}: {r.stderr.decode(errors='replace')[-200:]}")
    return array("h", r.stdout[:len(r.stdout) // 2 * 2])


def _db(pcm, t0, t1):
    s = pcm[int(t0 * _SR):int(t1 * _SR)]
    return 10 * math.log10(sum(v * v for v in s) / len(s) / 32768 ** 2 + 1e-12) if s else -120.0


def _longest_gap(pcm, t0, t1, floor=-45.0, win=0.1):
    """(seconds, start) of the longest silence in t0..t1."""
    best, run, at, t = 0.0, 0, t0, t0
    while t + win <= t1:
        run = run + 1 if _db(pcm, t, t + win) < floor else 0
        if run * win > best:
            best, at = run * win, t + win - run * win
        t += win
    return best, at


def _loudness(mp4):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    i = re.search(r"Integrated loudness:.*?I:\s+(-?[\d.]+) LUFS", r.stderr, re.S)
    p = re.search(r"True peak:.*?Peak:\s+(-?[\d.]+|-inf) dBFS", r.stderr, re.S)
    return (float(i.group(1)), float(p.group(1))) if r.returncode == 0 and i and p else (None, None)


def sound_problems(piece, mp4):
    piece = Path(piece)
    lufs, peak = _loudness(mp4)
    if lufs is None:
        return ["sound: the video has no readable audio track"]
    out = []
    if not LOUD_MIN <= lufs <= LOUD_MAX:
        out.append(f"sound: loudness {lufs:.1f} LUFS, must be {LOUD_MIN:.0f} to {LOUD_MAX:.0f}")
    if peak > PEAK_MAX:
        out.append(f"sound: true peak {peak:.1f} dB, clips above {PEAK_MAX:.0f}")
    lines = json.loads((piece / "voice.json").read_text())["lines"]
    voice, score = _pcm(piece / "voice" / "voice.wav"), _pcm(piece / "renders" / "audio-score.wav")
    levels = [_db(voice, l["t0"], l["t1"]) for l in lines]
    middle = sorted(levels)[len(levels) // 2]
    for l, db in zip(lines, levels):
        if db < LINE_FLOOR:
            out.append(f"sound: line '{l['id']}' is silent ({db:.0f} dB)")
        elif db < middle - LINE_DROP:
            out.append(f"sound: line '{l['id']}' is {middle - db:.0f} dB quieter than the rest")
    under = json.loads((piece / "piece.json").read_text())["voice"].get("music", -14)
    margins = sorted(db - (_db(score, l["t0"], l["t1"]) + under) for l, db in zip(lines, levels))
    if margins[len(margins) // 2] < VOICE_OVER_MUSIC:
        out.append(f"sound: the voice is only {margins[len(margins) // 2]:.0f} dB over the music, needs {VOICE_OVER_MUSIC:.0f}")
    gap, at = _longest_gap(voice, lines[0]["t0"], lines[-1]["t1"])
    if gap > VOICE_GAP_MAX:
        out.append(f"sound: the voice stops for {gap:.1f}s at {at:.1f}s")
    return out


def pacing_problems(piece, review):
    piece = Path(piece)
    voice = json.loads((piece / "voice.json").read_text())
    lines = voice["lines"]
    out = []
    density = re.search(r"^narration: .*density (PASS|FAIL)", review, re.M)
    if not density:
        out.append("pacing: the review did not report narration density")
    elif density.group(1) == "FAIL":
        out.append("pacing: a line is spoken faster than 3.5 words a second, or runs into the next one")
    for l in lines:
        n, dur = len(l["text"].split()), l["t1"] - l["t0"]
        if n >= 4 and n / max(dur, 0.01) < WPS_MIN:
            out.append(f"pacing: line '{l['id']}' takes {dur:.0f}s for {n} words")
    if not re.search(r"^dead beats: (PASS|WARN)", review, re.M):
        out.append("pacing: the review did not report dead beats")
    told = lines[-1]["t1"]                        # after the last word come the source card and the sign-off, which hold still on purpose
    for a, b in re.findall(r"^\s*WARN\s+([\d.]+)-([\d.]+)s: [\d.]+s with nothing new on screen", review, re.M):
        a, b = float(a), min(float(b), told)
        if b - a > DEAD_MAX:
            out.append(f"pacing: nothing new on screen from {a:.1f}s to {b:.1f}s")
    if not REEL_SECONDS[0] <= voice["duration"] <= REEL_SECONDS[1]:
        out.append(f"pacing: the reel runs {voice['duration']:.0f}s, must be {REEL_SECONDS[0]} to {REEL_SECONDS[1]}")
    return out


def problems(piece, mp4, review):
    if json.loads((Path(piece) / "piece.json").read_text())["format"]["width"] > 1080:
        return []                                 # long-form has its own human gates, and these limits were not measured on it
    return sound_problems(piece, mp4) + pacing_problems(piece, review)
