"""One simple Thelivu reel in the Light look: python3 build.py story.json out_dir

Always five screens: hook, key number, the document, who it affects, the name. Only words, numbers and pictures change.
out_dir/a must hold the fonts and the pictures the story names; out_dir/gsap.min.js the timeline library.
story["words"], when given, is [[word, t0, t1], ...] per screen, from the narration; otherwise times are estimated and the reel has music only."""
import json
import re
import sys
from pathlib import Path

ORDER = ["hook", "number", "document", "people"]
CLOSE = 4.6


def timing(d):
    t, screens, words = 0.0, {}, {}
    for k in ORDER:
        given = (d.get("words") or {}).get(k)
        start = t
        if given:
            words[k] = [[w, a + start, b + start] for w, a, b in given]
        else:
            t += .45
            words[k] = []
            for w in d[k]["say"].split():
                n = .17 + .045 * len(re.sub(r"\W", "", w))
                words[k].append([w, round(t, 3), round(t + n, 3)])
                t += n + (.42 if w[-1] in ".?" else .2 if w[-1] in ",:" else 0)
        t = words[k][-1][2] + .65
        screens[k] = [round(start, 3), round(t, 3)]
    screens["close"] = [round(t, 3), round(t + CLOSE, 3)]
    return screens, words


def build(story, out):
    d = json.loads(Path(story).read_text())
    for k in ORDER:
        if max(map(len, d[k].get("head", [""]))) > 16:
            raise SystemExit(f"{k}: a headline line is over 16 characters and would leave the screen")
    d["screens"], d["w"] = timing(d)
    d["dur"] = d["screens"]["close"][1]
    html = (Path(__file__).parent / "pattern.html").read_text()
    Path(out, "index.html").write_text(html.replace("__DUR__", str(d["dur"])).replace("__STORY__", json.dumps(d, ensure_ascii=False).replace("</", "<\\/")))
    Path(out, "timing.json").write_text(json.dumps(d, ensure_ascii=False))
    print({k: v for k, v in d["screens"].items()})


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
