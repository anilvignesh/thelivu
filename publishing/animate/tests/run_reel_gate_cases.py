"""Bad reels are stopped: the independent fact check, and the sound and pacing gate.

    python -m publishing.animate.tests.run_reel_gate_cases

No outside network, no keys, no database. Needs ffmpeg. The fact-check cases replay a checker's reply, so they prove what the code does with a
verdict (and with a dishonest one); they do not measure how well Gemini judges. The sound cases run on short clips made here.
"""
import copy
import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path

from publishing.animate import factcheck as fc
from publishing.animate import quality, worker

_fails = []


def check(name, ok, detail=""):
    if not ok:
        _fails.append(name)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n        {detail}"))


# ---- fact check
ROWS = [{"id": 1, "excerpt": "The number of active registered workers fell from 4,67,682 in March 2018 to 1,56,955 in March 2022."},
        {"id": 2, "excerpt": "The Board had not constituted the Welfare Fund as of March 2022."}]
KNOWN = "Welfare of Building and Other Construction Workers (cag-gujarat)"
STORY = {"name": "t", "title": "Construction workers' welfare", "caption": "Active registered workers fell from 4,67,682 to 1,56,955. Sources in bio.",
         "beats": [{"type": "compare", "head": ["Registered workers fell"], "refs": [1], "say": [{"id": "drop", "text": "Active registered workers fell to about one lakh fifty-seven thousand."}],
                    "data": {"a": {"value": 467682}, "b": {"value": 156955}, "bg_prompt": "a yard"}},
                   {"type": "excerpt", "head": ["No welfare fund"], "refs": [2], "say": [{"id": "fund", "text": "The board had not set up the welfare fund."}], "data": {"excerpt_of": 2}}]}
Q1, Q2 = "fell from 4,67,682 in March 2018 to 1,56,955 in March 2022", "had not constituted the Welfare Fund"


def honest(story):
    """A checker that supports every statement with a true quote from that statement's own evidence."""
    return [{"n": n, "verdict": "SUPPORTED", "quotes": [KNOWN if what == "title" else Q2 if ev == [ROWS[1]["excerpt"]] else Q1], "why": ""}
            for n, (what, _t, ev) in enumerate(fc.statements(story, ROWS), 1)]


def run_gate(story, results):
    fc._ask_gemini = lambda system, user: results if isinstance(results, str) else json.dumps({"results": results})
    return fc.gate(story, ROWS, known=KNOWN)


def fact_cases():
    print("independent fact check")
    s = copy.deepcopy(STORY)
    found = run_gate(s, honest(s))
    check("a supported script passes and may post itself", not found and fc.hold_reason(s) is None, (found, s.get("fact_check")))

    s["beats"][0]["data"].update(bg="b0.png", image="x.png"); s["beats"][0]["data"].pop("bg_prompt")
    check("adding the pictures afterwards keeps the pass", fc.hold_reason(s) is None)
    s["beats"][0]["say"][0]["text"] = "Active registered workers fell to fifty thousand."
    check("editing a spoken line afterwards holds the reel", "changed" in (fc.hold_reason(s) or ""))
    s = copy.deepcopy(STORY); run_gate(s, honest(s)); s["beats"][0]["data"]["b"]["value"] = 5
    check("editing a drawn figure afterwards holds the reel", "changed" in (fc.hold_reason(s) or ""))

    s = copy.deepcopy(STORY); r = honest(s)
    r[1] = {"n": 2, "verdict": "NOT_SUPPORTED", "quotes": [], "why": "the evidence gives a different number"}
    found = run_gate(s, r)
    check("a line the checker refuses is rejected", len(found) == 1 and "different number" in found[0] and fc.hold_reason(s), found)

    s = copy.deepcopy(STORY); r = honest(s); r[1]["quotes"] = []
    check("SUPPORTED without a quote is rejected", any("no evidence quoted" in f for f in run_gate(s, r)))
    r[1]["quotes"] = ["workers fell because the board was corrupt"]
    check("SUPPORTED with an invented quote is rejected", any("not in the cited passages" in f for f in run_gate(s, r)))
    r[1]["quotes"] = [Q2]
    check("a real quote from a passage the beat does not cite is rejected", any("not in the cited passages" in f for f in run_gate(s, r)))

    s = copy.deepcopy(STORY); s["caption"] = "Active registered workers fell from 4,67,682 to 1,65,955."
    check("a transposed figure is rejected even when the checker waves it through", any("165955" in f for f in run_gate(s, honest(s))))

    for name, reply in (("a reply that skips a statement", honest(STORY)[:-1]), ("a reply that is not JSON", "I think it is fine"), ("an empty list", [])):
        s = copy.deepcopy(STORY); run_gate(s, reply)
        check(f"{name} holds the reel", "did not run" in (fc.hold_reason(s) or ""), s.get("fact_check"))
    check("a story file with no fact check holds the reel", "did not run" in fc.hold_reason(STORY))
    s = copy.deepcopy(STORY); s["fact_check"] = {"status": "passed", "digest": "made up by the writer"}
    check("a pass the writer wrote itself holds the reel", fc.hold_reason(s) is not None)


def no_key_case():
    import shared.config
    old, shared.config.GEMINI_API_KEY = shared.config.GEMINI_API_KEY, ""
    s = copy.deepcopy(STORY)
    check("no Gemini key: nothing is raised, the reel is held", fc.gate(s, ROWS, known=KNOWN) == [] and "GEMINI_API_KEY" in fc.hold_reason(s))
    shared.config.GEMINI_API_KEY = old


def real_client_case():
    """The real google-genai client against a stand-in server on this machine: the request has to leave, and its answer has to come back."""
    import os
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import shared.config
    import shared.db
    answer, finish = json.dumps({"results": honest(STORY)}), ["STOP"]

    class Gemini(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": answer}]}, "finishReason": finish[0]}],
                               "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1}}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Gemini)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {"GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
    saved, key, usage = {k: os.environ.get(k) for k in env}, shared.config.GEMINI_API_KEY, shared.db.record_usage
    os.environ.update(env); shared.config.GEMINI_API_KEY = "test"; shared.db.record_usage = lambda **k: None
    try:
        s = copy.deepcopy(STORY)
        check("the real Gemini client sends the check and the script passes", fc.gate(s, ROWS, known=KNOWN) == [] and fc.hold_reason(s) is None, s.get("fact_check"))
        finish[0] = "MAX_TOKENS"; s = copy.deepcopy(STORY)
        check("a reply cut off at the limit holds the reel, even if it can be read", fc.gate(s, ROWS, known=KNOWN) == [] and "cut off" in (fc.hold_reason(s) or ""), s.get("fact_check"))
    finally:
        server.shutdown(); shared.config.GEMINI_API_KEY = key; shared.db.record_usage = usage
        for k, v in saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


# ---- sound and pacing
SR = 8000
LINES = [("a", 0.6, 9.6), ("b", 10.4, 19.4), ("c", 20.2, 31.0)]
WORDS = " ".join(["word"] * 24)
GOOD_REVIEW = """all cuts on grid within 1 frame: PASS
narration: 72 words, density PASS (<= 3.5 words/s, no overlaps), word hits PASS (<= 2 frames from a cut)
text: PASS (0 cut-off/overlap, 0 in the safe zone)
  WARN  12.00-15.50s: 3.5s with nothing new on screen (deadMax 3s) — add a move, a reveal or a cut
  WARN  29.00-39.00s: 10.0s with nothing new on screen (deadMax 3s) — add a move, a reveal or a cut
dead beats: WARN (2 stretches over 3s)
"""


def tone(path, level, hz=220, seconds=39.5):
    """level(t) -> amplitude 0..1"""
    pcm = array("h", (int(32000 * level(i / SR) * math.sin(2 * math.pi * hz * i / SR)) for i in range(int(seconds * SR))))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def speech(t, amp=0.2):
    return amp if any(a <= t < b for _i, a, b in LINES) else 0.0


def piece(root, name, voice=speech, score=lambda t: 0.05, mix="loudnorm=I=-14:TP=-1.5:LRA=11", audio=True, lines=None, duration=39.5):
    p = root / name
    (p / "voice").mkdir(parents=True); (p / "renders").mkdir()
    (p / "piece.json").write_text(json.dumps({"format": {"width": 1080}, "voice": {"music": -12}}))
    (p / "voice.json").write_text(json.dumps({"duration": duration, "lines": lines or [{"id": i, "text": WORDS, "t0": a, "t1": b} for i, a, b in LINES]}))
    tone(p / "voice" / "voice.wav", voice); tone(p / "renders" / "audio-score.wav", score, hz=110)
    mp4 = p / "renders" / "final.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=5:d=39.5", "-i", str(p / "voice" / "voice.wav"),
                    *(["-map", "0:v", "-map", "1:a", "-af", mix, "-ar", "48000", "-c:a", "aac"] if audio else ["-map", "0:v"]), str(mp4)], check=True)
    return p, mp4


def quality_cases(root):
    print("sound and pacing")
    def bad(name, want, review=GOOD_REVIEW, **kw):
        got = quality.problems(*piece(root, name.replace(" ", "-"), **kw), review)
        check(f"{name} is blocked", any(want in g for g in got), got)
    got = quality.problems(*piece(root, "good"), GOOD_REVIEW)
    check("a sound reel passes; short stillness and the end cards do not count", got == [], got)
    p, mp4 = piece(root, "wide", voice=lambda t: 0.0)
    (p / "piece.json").write_text(json.dumps({"format": {"width": 1920}, "voice": {"music": -12}}))
    check("a long-form video is not judged by the reel limits", quality.problems(p, mp4, "") == [])
    bad("no audio track", "no readable audio", audio=False)
    bad("a reel mastered far too quiet", "loudness", mix="volume=-20dB")
    bad("a clipping reel", "true peak", mix="volume=20dB")
    bad("a silent take", "line 'b' is silent", voice=lambda t: 0.0 if 10 < t < 20 else speech(t))
    bad("one very quiet take", "quieter than the rest", voice=lambda t: speech(t, 0.03 if 10 < t < 20 else 0.2))
    bad("music over the voice", "over the music", score=lambda t: 0.7)
    bad("a take with a hole in it", "the voice stops for", voice=lambda t: 0.0 if 23 < t < 27 else speech(t))
    bad("a take that runs on", "takes 11s for 5 words", lines=[{"id": i, "text": WORDS if i != "c" else "only these five short words", "t0": a, "t1": b} for i, a, b in LINES])
    bad("a reel that is too long", "must be 35 to 90", duration=130)
    bad("speech that is too dense", "faster than 3.5", review=GOOD_REVIEW.replace("density PASS", "density FAIL"))
    bad("a dead stretch in the story", "nothing new on screen from 12.0s to 19.5s", review=GOOD_REVIEW.replace("12.00-15.50s: 3.5s", "12.00-19.50s: 7.5s"))
    bad("a review that printed nothing", "did not report", review="")


def worker_cases(root):
    """The gate as the worker runs it: a bad piece raises (and is parked by main), a crashed review is not a pass."""
    print("worker")
    p, _ = piece(root, "worker-good"); q, _ = piece(root, "worker-bad", voice=lambda t: 0.0)
    real = worker._sh
    def steps(piece_dir, rc, review):
        worker._sh = lambda cmd, **kw: (rc, review) if "tools/review.mjs" in cmd else (0, "")
        try:
            return worker._render_steps(piece_dir), None
        except RuntimeError as e:
            return None, str(e)
        finally:
            worker._sh = real
    ok, err = steps(p, 0, GOOD_REVIEW); check("a good piece comes through", ok and not err, err)
    ok, err = steps(q, 0, GOOD_REVIEW); check("a voiceless piece is stopped", not ok and "sound:" in err, err)
    ok, err = steps(p, 1, "TypeError: boom"); check("a crashed review stops the reel", not ok and "review failed" in err, err)


def main():
    no_key_case()                    # first: it needs the real _ask_gemini, which fact_cases replaces
    real_client_case()               # likewise
    fact_cases()
    root = Path(tempfile.mkdtemp())
    try:
        quality_cases(root); worker_cases(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n" + "=" * 72)
    print(f"{len(_fails)} FAILURE(S): {_fails}" if _fails else "all reel gate cases pass")
    return 1 if _fails else 0


if __name__ == "__main__":
    sys.exit(main())
