"""python -m engine.research <command>

  story "the lead"            research and verify one lead
  check article.md            verify a finished text, or a saved evidence.json again
  compare --runs 561,564      Gemini against this tool on past stories

Each command prints what it may cost and does nothing else until you add --max-usd.
Files go to articles/drafts/research/, which git ignores.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path

from engine.research import investigate as inv
from engine.research import verify as ver
from engine.research.agent import Spend
from engine.research.web import Web, provider
from shared.config import ANTHROPIC_API_KEY, REPO_ROOT

OUT = REPO_ROOT / "articles" / "drafts" / "research"
LIKELY = {"story": "0.40 to 0.80", "check": "0.20 to 0.50"}      # one real story: 0.44 to research, 0.38 to check


def folder(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or "story"
    d = OUT / f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m engine.research", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("story", "check", "compare"))
    ap.add_argument("what", nargs="?", default="", help="the lead, or the file to check")
    ap.add_argument("--runs", default="", help="compare: run ids, comma-separated")
    ap.add_argument("--stories", type=int, default=3, help="compare: how many recent stories")
    ap.add_argument("--resume", help="compare: the folder of a stopped run, whose finished steps are kept")
    ap.add_argument("--max-usd", type=float, help="hard spending limit; without it nothing runs")
    a = ap.parse_args(argv)
    if a.command != "compare" and not a.what:
        ap.error(f"{a.command} needs {'a lead' if a.command == 'story' else 'a file'}")

    stories = []
    if a.command == "compare":
        from engine import model_compare as mc
        from engine.research import compare
        ids = [int(x) for x in a.runs.split(",") if x.strip()]
        stories = mc.load_stories(ids, len(ids) or a.stories)
        if not stories:
            sys.exit("no published runs found; is DATABASE_URL set?")
        likely = f"{compare.LIKELY_PER_STORY * len(stories):.2f}"
    else:
        likely = LIKELY[a.command]
    print(f"search: {provider()[0]} | likely cost: ${likely}")
    if not find_spec("liteparse"):
        print("warning: liteparse is not installed, so PDFs cannot be read (pip install liteparse)")
    if not a.max_usd:
        print("nothing was run; add --max-usd to set a limit and start")
        return
    import anthropic
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY or None)

    if a.command == "compare":
        d = folder("compare")
        earlier = json.loads((Path(a.resume) / "results.json").read_text(encoding="utf-8")) if a.resume else None
        print(compare.run(client, stories, a.max_usd, d, earlier), d, sep="\n")
        return
    spend = Spend(a.max_usd)
    if a.command == "story":
        d = folder(a.what)
        # The verifier must always have money left, so the investigator gets at most 60%.
        dossier = inv.investigate(client, a.what, Spend(a.max_usd * 0.6, spend))
        (d / "dossier.md").write_text(inv.render(dossier), encoding="utf-8")
        (d / "evidence.json").write_text(json.dumps(dossier.as_dict(), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
        rep = ver.verify(client, spend, dossier=dossier, web=Web(client, dossier.store, spend))
    else:
        text = Path(a.what).read_text(encoding="utf-8")
        d = folder(Path(a.what).stem)
        if a.what.endswith(".json"):                        # a saved evidence.json: verify that dossier again
            dossier = inv.Dossier.from_dict(json.loads(text))
            rep = ver.verify(client, spend, dossier=dossier, web=Web(client, dossier.store, spend))
        else:
            rep = ver.verify(client, spend, text=text)
    (d / "verification.md").write_text(ver.render(rep), encoding="utf-8")
    if rep.stopped:
        print(f"DID NOT FINISH: {rep.stopped}")
    print(f"gate: {rep.gate}\nspent: ${spend.usd:.2f} {spend.by}\n{d}")


if __name__ == "__main__":
    main()
