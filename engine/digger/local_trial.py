"""Try a local model on audit report extraction, next to the Haiku reader in use.

    python -m engine.digger.local_trial --model NAME report1.txt report2.pdf
    python -m engine.digger.local_trial --haiku report1.txt report2.pdf

Same prompt, chunk size, parser and quote check as engine/analyst.py, so the
numbers say how the local model would do in that seat. Saves to no database.
The local run is free. --haiku bills the Anthropic key, well under a cent a chunk.

The local server needs a context window of at least 12,000 tokens. Ollama's default
is smaller and it cuts the prompt short WITHOUT an error, which looks like a
poor model. `prompt_tokens` in the output is how you tell.
"""
import argparse
import json
import time
import urllib.request
from pathlib import Path


def ask_local(base_url, model, prompt, timeout):
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        data=json.dumps({"model": model, "temperature": 0, "max_tokens": 4000,
                         "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.loads(r.read())
    return (body["choices"][0]["message"].get("content") or "",
            (body.get("usage") or {}).get("prompt_tokens"))


def ask_haiku(prompt):
    import anthropic
    from engine.analyst import MODEL
    from shared.config import ANTHROPIC_API_KEY
    r = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY).messages.create(
        model=MODEL, max_tokens=4000, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in r.content if b.type == "text"), r.usage.input_tokens


def score(raw, piece):
    """(findings whose quote is in the text, findings whose quote is not).

    Stricter than the pipeline, which lets a finding with a very short or missing
    quote through unchecked: here that counts as unquoted.
    """
    from engine.analyst import _parse
    from engine.digger.extract import _grounded
    good, bad = [], []
    for f in _parse(raw):
        ok = _grounded(f, piece) and f["excerpt"]
        (good if ok else bad).append(f)
    return good, bad


def main():
    from engine.analyst import CATEGORIES, _PROMPT, chunk
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--model")
    who.add_argument("--haiku", action="store_true")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434")
    ap.add_argument("--chunks", type=int, default=2, help="chunks read per document")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("files", nargs="+", type=Path)
    a = ap.parse_args()

    for path in a.files:
        if path.suffix.lower() == ".pdf":
            from engine.digger.fetch import pdf_to_text
            text = pdf_to_text(path.read_bytes())
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
        for n, piece in enumerate(chunk(text)[:a.chunks], 1):
            prompt = _PROMPT.format(where="a state", year="an unstated year",
                                    cats=", ".join(CATEGORIES), text=piece)
            start = time.time()
            row = {"file": path.name, "chunk": n, "prompt_chars": len(prompt)}
            try:
                raw, row["prompt_tokens"] = (ask_haiku(prompt) if a.haiku else
                                             ask_local(a.base_url, a.model, prompt, a.timeout))
                good, bad = score(raw, piece)
                row.update(quoted=len(good), not_quoted=len(bad),
                           no_json="[" not in raw, findings=good)
            except Exception as e:                          # noqa: BLE001
                row["error"] = str(e)[:200]
            row["seconds"] = round(time.time() - start, 1)
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
