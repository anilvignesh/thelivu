"""Public corrections: the fix, the dated note on the story, and the public log.

    python -m publishing.tests.run_correction_cases

No network and no production database: a throwaway SQLite file, and the real web
server on a local port. To run the same cases against Postgres (the production
dialect, which takes a different write path), point TEST_DATABASE_URL at an EMPTY
scratch database.

What it guards against is a silent edit (a changed story with no note), a quiet
deletion (a log entry that disappears with its story), and a correction that
re-dates the story it corrects.
"""
import os
import sys
import tempfile

os.environ.pop("DATABASE_URL", None)
os.environ.pop("DATABASE_PUBLIC_URL", None)
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
_TMPDB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMPDB.close()
os.environ["DB_PATH"] = _TMPDB.name

import urllib.error                                     # noqa: E402
import urllib.request                                   # noqa: E402
from pathlib import Path                                # noqa: E402

import command_center.db                                # noqa: E402,F401  (pools shared.db on Postgres)
from publishing.corrections import CorrectionError, record    # noqa: E402
from publishing.fileserver import start                 # noqa: E402
from publishing.sitestyle import nice_date             # noqa: E402
from shared.db import (_conn, get_public_corrections, get_run, init_db, save_correction,  # noqa: E402
                       save_publication, save_run, set_run_slug, update_run)

_fails = []


def check(name, cond, detail=""):
    if not cond:
        _fails.append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + ("" if cond else f"\n        {detail}"))


def refused(name, *args):
    before = len(get_public_corrections())
    try:
        record(*args)
        check(name, False, "it was accepted")
    except CorrectionError:
        check(name, len(get_public_corrections()) == before, "refused, but a row was written")


DRAFT = """# DRAFT — for human review

# Audit finds 14 wards without a doctor

## The audit covers one year.

The report counted **14 wards** without a doctor.

*Confidence: Confirmed — read from the report itself.*
"""
FIXED = DRAFT.replace("14 wards", "41 wards")
NOTE = "We reported 14 wards. The audit's table says 41."


def story(status="published", draft=DRAFT):
    rid = save_run("vid", "test", "line", "PASS", draft_text=draft, status=status)
    set_run_slug(rid, f"{rid}-audit-finds")
    if status == "published":
        save_publication(rid, [1], "Confirmed")
    return rid


def server():
    srv = start(Path(tempfile.mkdtemp()), 0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def get(path):
        try:
            with urllib.request.urlopen(base + path) as r:
                return r.status, r.read().decode(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers
    return get


def t_refusals():
    print("\na correction is refused, and nothing is written, when:")
    rid = story()
    refused("there is no note", rid, "  ", FIXED, DRAFT)
    refused("the note is not text", rid, None, FIXED, DRAFT)
    refused("the run does not exist", 99999, NOTE)
    refused("the run is not published", story("pending_human"), NOTE, FIXED, DRAFT)
    refused("the corrected story is empty", rid, NOTE, " \n", DRAFT)
    refused("the story changed since the editor opened it", rid, NOTE, FIXED, DRAFT + "older")
    refused("the editor does not say what they started from", rid, NOTE, FIXED)
    check("the story is untouched", get_run(rid)["draft_text"] == DRAFT)
    check("the write itself also refuses a stale text",
          save_correction(rid, "h", NOTE, "stale", FIXED) is None and get_run(rid)["draft_text"] == DRAFT)


def t_story_and_log(get):
    print("\na correction shows on the story and in the log:")
    rid = story()
    old_date = "2026-01-05T10:00:00"
    conn = _conn()
    conn.cursor().execute(f"UPDATE pipeline_runs SET updated_at = '{old_date}' WHERE id = {rid}")
    conn.commit()
    conn.close()
    url = f"/a/{rid}-audit-finds"
    check("an uncorrected story carries no note", 'class="correction"' not in get(url)[1])

    record(rid, NOTE, FIXED, DRAFT)
    date = str(get_public_corrections(rid)[0]["corrected_at"])[:10]
    code, page, _ = get(url)
    check("the story still serves", code == 200, code)
    check("the error is fixed on the story", "41 wards without" in page and "14 wards without" not in page)
    check("the note is dated", f"Correction, {nice_date(date)}" in page)
    check("the note says what changed", "We reported 14 wards." in page)
    check("the note sits above the story text", page.index("We reported 14") < page.index("The report counted"))
    check("the story keeps its published date", "Published 5 January 2026" in page)

    code, log, headers = get("/corrections")
    check("the log serves", code == 200, code)
    check("the log is never cached", headers["Cache-Control"] == "no-cache")
    check("the log says when it starts", "stories published from 2 January 2027" in log)
    check("the log links the story by its corrected headline",
          f'<a href="{url}">Audit finds 41 wards without a doctor</a>' in log)
    check("the log has the date and the note", nice_date(date) in log and "We reported 14 wards." in log)

    conn = _conn()
    cur = conn.cursor()
    cur.execute(f"SELECT draft_before, draft_after FROM corrections WHERE run_id = {rid}")
    check("the text before and after is kept", tuple(cur.fetchone()) == (DRAFT, FIXED))
    conn.close()

    record(rid, "The <b>audit</b> covers [two years](https://example.org/a).")
    page = get(url)[1]
    check("a second correction joins the first", "covers <a href=" in page and "We reported 14 wards." in page)
    check("the newest correction comes first", page.index("two years") < page.index("We reported 14"))
    check("markup in a note is inert", "&lt;b&gt;audit" in page and "<b>audit" not in page)
    check("a note alone leaves the text as it was", get_run(rid)["draft_text"] == FIXED)

    update_run(rid, status="killed")
    log = get("/corrections")[1]
    check("a pulled story stays in the log", "We reported 14 wards." in log)
    check("...without a link that would 404", url not in log and get(url)[0] == 404)


def t_empty_and_links(get):
    print("\nthe log is reachable:")
    check("an empty log says so", "No corrections recorded yet." in get("/corrections")[1])
    rid = story()
    check("the homepage links it", 'href="/corrections"' in get("/")[1])
    check("every story links it", 'href="/corrections"' in get(f"/a/{rid}")[1])


def t_command_center():
    print("\nthe command center records it:")
    os.environ["DASHBOARD_PASSWORD"] = "test"
    from starlette.testclient import TestClient
    from command_center.app import app
    cc, rid = TestClient(app), story()
    body = {"note": NOTE, "draft_text": FIXED, "base_text": DRAFT}
    check("signed out is refused", cc.post(f"/api/runs/{rid}/corrections", json=body).status_code == 401)
    cc.post("/api/login", json={"password": "test"})
    check("a missing note is refused",
          cc.post(f"/api/runs/{rid}/corrections", json={**body, "note": ""}).status_code == 400)
    check("a published story cannot be edited without a note",
          cc.patch(f"/api/runs/{rid}", json={"draft_text": FIXED}).status_code == 400)
    check("a correction is accepted", cc.post(f"/api/runs/{rid}/corrections", json=body).status_code == 200)
    check("the story's detail lists it",
          [c["note"] for c in cc.get(f"/api/runs/{rid}").json()["corrections"]] == [NOTE])
    check("the text is fixed", get_run(rid)["draft_text"] == FIXED)


if __name__ == "__main__":
    init_db()
    get = server()
    t_empty_and_links(get)
    t_refusals()
    t_story_and_log(get)
    t_command_center()
    print(f"\n{'FAILED: ' + ', '.join(_fails) if _fails else 'all passed'}")
    sys.exit(1 if _fails else 0)
