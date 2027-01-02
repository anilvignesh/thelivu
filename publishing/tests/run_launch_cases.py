"""The 1.0 launch switch: which stories are on which front page, and in which design.

    python -m publishing.tests.run_launch_cases

No network and no production database: a throwaway SQLite file and the real web server on a local port.
"""
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

os.environ.pop("DATABASE_URL", None)
os.environ.pop("DATABASE_PUBLIC_URL", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="launch_"), "scratch.db")

from publishing.fileserver import start     # noqa: E402
from shared import config, db               # noqa: E402

assert not db._is_postgres(), "refusing to run against a real database"
_fails = []
BAR = "This is the Thelivu beta"


def check(name, cond, detail=""):
    if not cond:
        _fails.append(name)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + ("" if cond else f"\n        {detail}"))


def story(title, when, status="published"):
    rid = db.save_run("v", "t", "l", "PASS", draft_text=f"# {title}\n\nBody of it.\n\n> The record's words.\n\n## Sources\n\n- [A](https://a.test)", status=status)
    db.set_run_slug(rid, f"{rid}-s")
    db.save_publication(rid, [1], "Confirmed")
    conn = db._conn()
    conn.execute("UPDATE publications SET published_at = ? WHERE run_id = ?", (when, rid))
    conn.commit()
    conn.close()
    return rid


def main():
    db.init_db()
    srv = start(Path(tempfile.mkdtemp()), 0)

    def get(path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}") as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, ""

    for i in range(31):
        story(f"Filler {i:02d}", f"2026-11-01 00:00:{i:02d}")
    old, flagship = story("Oldstory", "2026-12-01 00:00:00"), story("Flagship", "2026-12-13 00:00:00")
    new, pulled = story("Newstory", "2026-12-25 00:00:00"), story("Pulled", "2026-12-02 00:00:00", status="killed")

    for label, at in (("off", ""), ("set for later", "2999-01-01 00:00:00"), ("not a time", "soon")):
        print(f"\nlaunch {label}:")
        config.LAUNCH_AT, config.LAUNCH_STORIES = at, [flagship]
        home = get("/")[1]
        check("one front page with every story", all(t in home for t in ("Oldstory", "Flagship", "Newstory")))
        check("no beta anywhere", get("/beta")[0] == 404 and "/beta" not in home and BAR not in get(f"/a/{old}-s")[1])

    print("\nlaunched:")
    config.LAUNCH_AT, config.LAUNCH_STORIES = "2026-12-20 00:00:00", [flagship]
    home, (code, beta), (_, beta2) = get("/")[1], get("/beta"), get("/beta?page=2")
    check("the front page holds 1.0 stories and the named one", "Newstory" in home and "Flagship" in home and "Oldstory" not in home and "Filler" not in home)
    check("it links to the beta", 'href="/beta"' in home)
    check("the beta holds the rest", code == 200 and "Oldstory" in beta and "Newstory" not in beta and "Flagship" not in beta)
    check("the beta says so", BAR in beta and 'href="/">Go to Thelivu 1.0' in beta)
    check("the beta has older pages of its own", 'href="/beta?page=2"' in beta and "Filler 00" in beta2 and 'href="/beta">&larr; Newer' in beta2)
    check("no story that was taken down", "Pulled" not in beta + beta2 and get(f"/a/{pulled}-s")[0] == 404)
    check("the old promises are gone", not any(w in (beta + beta2).lower() for w in ("fact-checked", "every claim", "verified")))
    o, n, f = (get(f"/a/{r}-s")[1] for r in (old, new, flagship))
    check("an old link opens in the old design", BAR in o and "Body of it." in o and 'href="https://a.test"' in o and 'href="/beta"' in o)
    check("new and named stories open in the new one", BAR not in n and BAR not in f and "Body of it." in f)
    real = db.is_beta_story
    db.is_beta_story = lambda *a: 1 / 0
    check("a failed check never takes a story down", get(f"/a/{old}-s")[0] == 200)
    db.is_beta_story = real
    config.LAUNCH_STORIES = []
    check("with no story named, the date alone decides", "Flagship" in get("/beta")[1] and "Flagship" not in get("/")[1])
    config.LAUNCH_AT = "2026-12-26 00:00:00"
    check("an empty 1.0 front page still serves", get("/")[0] == 200 and 'href="/beta"' in get("/")[1])
    srv.shutdown()
    print(f"\n{len(_fails)} failed" if _fails else "\nall passed")
    sys.exit(bool(_fails))


if __name__ == "__main__":
    main()
