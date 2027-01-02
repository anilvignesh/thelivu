"""One-off, approved by Vignesh 2027-01-02: correct story 561, withdraw 298, 333, 392, 416.

No public notes or log entries: Vignesh treats stories up to now as an alpha version,
and public corrections start with stories published from here on.

    python -m ops.oneoff.indore.apply          # dry run, writes nothing
    python -m ops.oneoff.indore.apply --apply

Safe to re-run: a story already corrected or withdrawn is skipped. Telegram is not touched.
"""
import hashlib
import sys
from pathlib import Path

from publishing.parser import extract_headline
from shared.db import _conn, _is_postgres, get_run, list_bio_links, delete_bio_link, update_run

HERE = Path(__file__).parent
BASE_561 = "10071b073808e8fdf39184333dba1e0ac8a6ff52394184dea7dc09e9bee89813"
NEW_561 = (HERE / "561.md").read_text(encoding="utf-8")
WITHDRAW = (392, 416, 298, 333)


def bio_rows(rid):
    return [b for b in list_bio_links() if f"/a/{rid}-" in b["url"] or b["url"].endswith(f"/a/{rid}")]


def main(apply):
    run = get_run(561)
    if run["draft_text"] == NEW_561:
        print("561 already corrected")
    else:
        sha = hashlib.sha256(run["draft_text"].encode()).hexdigest()
        if run["status"] != "published" or sha != BASE_561:
            sys.exit(f"STOP: 561 is {run['status']} with text {sha[:12]}, not what was reviewed")
        print("561: replace text, keep the published date")
        if apply:
            # not update_run: that moves updated_at, which the page shows as "Published"
            ph = "%s" if _is_postgres() else "?"
            conn = _conn()
            conn.cursor().execute(f"UPDATE pipeline_runs SET draft_text = {ph} WHERE id = 561 AND draft_text = {ph}",
                                  (NEW_561, run["draft_text"]))
            conn.commit()
            conn.close()
    for b in bio_rows(561):
        print("561: bio link title", b["id"])
        if apply:
            ph = "%s" if _is_postgres() else "?"
            conn = _conn()
            conn.cursor().execute(f"UPDATE bio_links SET title = {ph} WHERE id = {ph}",
                                  (extract_headline(NEW_561), b["id"]))
            conn.commit()
            conn.close()
    for rid in WITHDRAW:
        run = get_run(rid)
        if run["status"] == "published":
            print(f"{rid}: withdraw")
            if apply:
                update_run(rid, status="killed")
        else:
            print(f"{rid}: already {run['status']}")
        for b in bio_rows(rid):
            print(f"{rid}: remove bio link {b['id']}")
            if apply:
                delete_bio_link(b["id"])


if __name__ == "__main__":
    main("--apply" in sys.argv)
    print("applied" if "--apply" in sys.argv else "dry run, nothing written")
