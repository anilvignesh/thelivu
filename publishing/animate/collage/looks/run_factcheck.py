"""Run the reel fact check on a hand-made reel: python3 run_factcheck.py paddy-factcheck.json, from a checkout whose environment has GEMINI_API_KEY.

The statements go in groups of 8, because the checker's reply for a whole one-minute reel can be cut off. The rules, model and judging are the live ones."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from publishing.animate import factcheck as fc  # noqa: E402

d = json.loads(Path(sys.argv[1]).read_text())
if any("TO FILL" in r["excerpt"] for r in d["rows"]):
    sys.exit("Some evidence is not filled in yet.")
items = fc.statements(d["story"], d["rows"])
print(len(items), "statements")
found = []
for i in range(0, len(items), 8):
    part = items[i:i + 8]
    user = f"SOURCE: {d['known']}\n\n" + "\n\n".join(
        f"STATEMENT {n} ({what}): {text}\nEVIDENCE:\n" + "\n".join(f"- {e}" for e in ev) for n, (what, text, ev) in enumerate(part, 1))
    found += fc.judge(part, json.loads(fc._ask_gemini(fc._SYSTEM, user)), d["known"])
print("PASSED" if not found else "\n".join(f"- {x}" for x in found))
