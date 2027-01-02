"""Run the reel fact check on a hand-made reel: python3 run_factcheck.py paddy-factcheck.json, from a checkout whose environment has GEMINI_API_KEY."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from publishing.animate.factcheck import check, statements  # noqa: E402

d = json.loads(Path(sys.argv[1]).read_text())
print(len(statements(d["story"], d["rows"])), "statements")
found = check(d["story"], d["rows"], known=d["known"])
print("PASSED" if not found else "\n".join(f"- {x}" for x in found))
