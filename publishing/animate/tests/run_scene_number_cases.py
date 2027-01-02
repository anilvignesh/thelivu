"""A declared figure is drawn with every digit it was declared with: 6.37 per cent never appears as 6.

    python -m publishing.animate.tests.run_scene_number_cases

Runs the real scene code (reel and long-form) in node with the drawing calls recorded instead of painted. Needs node; no network, keys or browser.
"""
import json
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
CASES = [   # (name, beat type, data, every string that must be drawn, as the final frame shows it)
    ("compare, a decimal and a whole number", "compare", {"a": {"label": "a", "value": 6.37}, "b": {"label": "b", "value": 8}, "unit": "%"}, ["6.37%", "8%"]),
    ("compare, whole numbers", "compare", {"a": {"label": "a", "value": 258}, "b": {"label": "b", "value": 31}}, ["258", "31"]),
    ("compare, Indian commas", "compare", {"fmt": "inr", "a": {"label": "a", "value": 467682}, "b": {"label": "b", "value": 12345678}}, ["4,67,682", "1,23,45,678"]),
    ("compare, Indian commas and decimals", "compare", {"fmt": "inr", "a": {"label": "a", "value": 1234.5}, "b": {"label": "b", "value": 999}}, ["1,234.5", "999"]),
    ("share, decimals not declared", "share", {"value": 69.33, "label": "x"}, ["69.33%"]),
    ("share, more decimals declared than used", "share", {"value": 8.5, "decimals": 2, "label": "x"}, ["8.50%"]),
    ("figure, decimals not declared", "figure", {"value": 1234.56, "prefix": "₹", "suffix": " crore", "label": "x"}, ["₹1,234.56 crore"]),
    ("figure, decimals declared too low", "figure", {"value": 40.25, "decimals": 1, "label": "x"}, ["40.25"]),
    ("figure, four decimals take no comma", "figure", {"value": 0.1234, "label": "x"}, ["0.1234"]),
    ("figure, a year", "figure", {"value": 2017, "label": "x"}, ["2017"]),
    ("figure, a count", "figure", {"value": 1316000, "label": "x"}, ["1,316,000"]),
]
_JS = r"""
const fs = require('fs'), vm = require('vm');
const { lib, cases } = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};
for (const f of ['scenes.js', 'scenes_wide.js']) {
  const src = fs.readFileSync(lib + '/' + f, 'utf8');
  const grab = (re) => (src.match(re) || [''])[0];
  const pick = (name) => grab(new RegExp('^SCENE\\.' + name + ' = [\\s\\S]*?^};', 'm'));
  const code = [/^const places = .*$/m, /^const commas = .*$/m, /^const inr = .*$/m, /^const num = .*$/m].map(grab).join('\n') + '\n' + ['compare', 'share', 'figure'].map(pick).join('\n');
  out[f] = cases.map(([, type, data]) => {
    const drawn = [], none = () => {}, ctx = new Proxy({}, { get: () => none, set: () => true });
    const box = { SCENE: {}, ctx, Math, INK: 0, GOLD: 0, LATE: 0, CREAM: 0, DIM: 0, SERIF: 0, CX: 0, HIT: 0, fillAll: none, heads: none, furniture: none, fade: none, rgbaM: none,
      wrapLines: () => [], itemT: () => 0, runS: () => 1, clamp: (x) => Math.min(1, Math.max(0, x)), keysM: (k) => k[k.length - 1][1],
      mText: (s) => drawn.push(s), onBlock: (s) => drawn.push(s) };
    vm.runInNewContext(code + '\nSCENE[type]({ t0: 0, beat: { data } });', Object.assign(box, { type, data }));
    return drawn;
  });
}
console.log(JSON.stringify(out));
"""


def main():
    r = subprocess.run(["node", "-e", _JS], input=json.dumps({"lib": str(LIB), "cases": CASES}), capture_output=True, text=True, timeout=60)
    if r.returncode:
        print(r.stderr[-1500:])
        return 1
    bad = 0
    for f, drawn in json.loads(r.stdout).items():
        for (name, _t, _d, want), got in zip(CASES, drawn):
            ok = got == want
            bad += not ok
            print(f"  {'PASS' if ok else 'FAIL'}  {f}: {name}" + ("" if ok else f"\n        drew {got}, wanted {want}"))
    print("\n" + "=" * 72)
    print(f"{bad} FAILURE(S)" if bad else "all scene number cases pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
