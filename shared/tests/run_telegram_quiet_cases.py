"""The Telegram chat stays usable: one summary a day, and a message only when the owner is needed.

    python -m shared.tests.run_telegram_quiet_cases

Runs on a throwaway SQLite file with Telegram stubbed out. No network.

Why (2 January 2027): the health digest went out on every 2-minute tick while any component
was broken, and every routine notice was its own message, so the chat became unusable and the
few cards that needed a tap were lost in it.
"""
import asyncio
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

os.environ.pop("DATABASE_URL", None)
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="thelivu-quiet-"), "test.db")

from shared import daily_summary, db, inbox, notify                 # noqa: E402

assert not db._is_postgres(), "refusing to run against a real database"
db.init_db()
import engine.agents.orchestrator as orch                           # noqa: E402

fails = []
pushed = []


def check(name, got, want):
    if got != want:
        fails.append(name)
    print(f"  {'PASS' if got == want else 'FAIL'}  {name}" + ("" if got == want else f"\n        got {got!r}\n        want {want!r}"))


notify.send = lambda text, **k: pushed.append(text) or True
orch._tg_post = lambda chat, text, **k: pushed.append(text) or len(pushed)


def sent_by(fn):
    pushed.clear()
    fn()
    return len(pushed)


def sql(q, *a):
    c = db._conn()
    try:
        cur = c.cursor()
        cur.execute(q, a)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def run(title, status, days=0, draft=None, **kw):
    rid = db.save_run(video_id=f"v-{title}", source="t", throughline=title, trust_gate="HOLD", status=status, **kw)
    when = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    sql("UPDATE pipeline_runs SET created_at = ?, draft_text = ? WHERE id = ?", when, draft, rid)
    return rid


print("\nwhat is sent at once:")
check("a routine notice is not", sent_by(lambda: orch._notify("Thelivu daily cycle: no leads")), 0)
check("a card without buttons is not", sent_by(lambda: orch._notify_card("📡", "Source silent")), 0)
check("a card with buttons is", sent_by(lambda: orch._notify_card("📝", "Script", reply_markup={"inline_keyboard": []})), 1)
check("an urgent notice is", sent_by(lambda: orch._notify("expired", now=True)), 1)
with orch.answering_owner(True):
    check("the result of something the owner asked for is", sent_by(lambda: orch._notify_card("🗑", "Topic dropped")), 1)
check("and that ends with the request", sent_by(lambda: orch._notify_card("🗑", "Lead dropped")), 0)
check("all six are saved", len(db.get_engine_events()), 6)
check("neither kept nor delivered notices read as lost ones", db.undelivered_events(), [])
real = db.record_event
db.record_event = lambda *a, **k: 1 / 0
check("a notice that cannot be saved is sent", sent_by(lambda: (orch._notify("x"), notify.note("y"))), 2)
db.record_event = real

print("\na job that keeps failing, retried every 2 minutes for 3 days:")
start, now_ = datetime(2026, 9, 10, tzinfo=timezone.utc), None
first = last = ""
kept = urgent = 0
for i in range(3 * 720):
    now_ = start + timedelta(minutes=2 * i)
    due, now_flag = notify.should_report(bool(first), first, last, now_, timedelta(hours=6))
    first = first or now_.isoformat()
    if due:
        last = now_.isoformat()
        urgent += now_flag
        kept += not now_flag
check("one message of its own, at six hours", urgent, 1)
check("and one line a day in the summary", kept, 3)

print("\nthe daily summary:")
db.kv_set("cost_report_utc", "14:30")
day = datetime.now(timezone.utc).replace(hour=14, minute=40, second=0, microsecond=0)
check("not before its time", daily_summary.due(day.replace(minute=10)), False)
for i in range(4):
    orch._notify_card("⚠️", f"Run #{i} halted at verify")
pushed.clear()
count = sum(daily_summary.send_if_due(day + timedelta(minutes=2 * i)) for i in range(200))
check("a whole evening of ticks sends one", (count, len(pushed)), (1, 1))
text = pushed[0]
check("the same problem is one line with a count", "halted at verify (4 times)" in text, True)
check("it fits in one message", len(text) < notify.LIMIT, True)
check("tomorrow sends again", daily_summary.due(day + timedelta(days=1)), True)
pushed.clear()
daily_summary.send_if_due(day + timedelta(days=1))
check("without repeating yesterday's notices", "halted at verify" in pushed[0], False)
notify.send = lambda text, **k: False
daily_summary.send_if_due(day + timedelta(days=2))
check("one Telegram refused is tried again", daily_summary.due(day + timedelta(days=2)), True)
notify.send = lambda text, **k: pushed.append(text) or True
items, inbox.items = inbox.items, lambda: 1 / 0
check("a section that fails says so", "Waiting on you: could not be read" in daily_summary.build(day)[0], True)
inbox.items = items

orch._tg_post, real_post = lambda *a, **k: None, orch._tg_post
orch._notify("⚠️ published with a legal flag", now=True)
orch._tg_post = real_post
check("an urgent notice Telegram refused is in the next summary", "published with a legal flag" in daily_summary.build(day)[0], True)

print("\na re-check that a provider outage stops:")
rid = run("Rechecked", "held")
orch._run_spine, real_spine = lambda *a, **k: k["on_pause"](RuntimeError("529 overloaded")), orch._run_spine
pushed.clear()
with orch.answering_owner(True):
    orch.recheck_run(rid)
orch._run_spine = real_spine
check("the story is held again and the owner is told once", (db.get_run(rid)["status"], len(pushed)), ("held", 1))
db.update_run(rid, status="killed")

print("\nthe inbox:")
draft = run("A draft", "pending_human", draft="text")
held = [run(f"Held {n}", "held", days=n) for n in (1, 20, 40)]
written = run("Held with a draft", "hold", days=2, draft="text")
run("Killed", "killed")
for status in ("held", "ready", "posted"):
    sql("INSERT INTO reels (run_id, status, kind) VALUES (?, ?, 'animate')", run(f"Reel {status}", "published"), status)
backlog = run("Before autopublish", "published")
sql("UPDATE pipeline_runs SET created_at = '2026-07-01 00:00:00' WHERE id = ?", backlog)
sql("INSERT INTO reels (run_id, status, kind) VALUES (?, 'ready', 'animate')", backlog)
for name in ("Feed", "Tribunal", "tribunal ", "Tribunal"):
    sql("INSERT INTO source_proposals (name, status, proposed_at) VALUES (?, 'pending', '2026-08-01 00:00:00')", name)
run("Halted", "needs_attention", days=3)
live = inbox.items()
check("reels first, sources last; what posts itself is left out",
      [(i["kind"], i["title"]) for i in live],
      [("reel", "Before autopublish"), ("reel", "Reel held"), ("draft", "A draft"),
       ("held", "Held with a draft"), ("held", "Held 40"), ("held", "Held 20"), ("held", "Held 1"), ("halted", "Halted"), ("source", "Tribunal"), ("source", "Feed")])
check("counted in words", inbox.counts_line(live), "2 reels, 1 draft, 4 stories on hold, 1 story that stopped part way, 2 suggested sources")
check("after a decision comes the item that followed it",
      inbox.after(live[1]["key"], live, [i for i in live if i is not live[1]])["title"], "A draft")
check("after the last there is none", inbox.after(live[-1]["key"], live, live), None)

print("\nclearing old items together:")
hit = inbox.old("held", live)
check("only the old ones are offered", [i["title"] for i in hit], ["Held 40", "Held 20"])
token = inbox.offer_clear("held", hit)
db.update_run(held[1], status="recheck_requested")               # decided elsewhere before the tap
check("one dealt with meanwhile is left alone", inbox.clear(token), 1)
check("it is not recorded as a kill", db.get_run(held[2])["status"], "expired")
check("a second tap changes nothing", inbox.clear(token), 1)
check("undo puts it back", (inbox.undo(token), db.get_run(held[2])["status"]), (1, "held"))
check("an unknown list clears nothing", inbox.clear("nope"), None)

print("\nthe bot's cards:")
db.update_run(held[1], status="held")
from thelivu_bot import bot                                          # noqa: E402

chat = []


class Message:
    def __init__(self, text=""):
        self.text, self.caption, self.chat = text, None, self

    async def send_message(self, text, **k):
        chat.append((text, k.get("reply_markup")))
    reply_text = send_message

    async def delete(self):
        chat.append(("deleted", None))


def tap(data, text=""):
    async def noop(*a, **k):
        pass
    chat.clear()
    q = NS(data=data, message=Message(text), answer=noop, edit_message_reply_markup=noop)
    asyncio.run(bot.button_callback(NS(callback_query=q), None))
    return [t for t, _ in chat]


def buttons(i=-1):
    return [b.callback_data for row in chat[i][1].inline_keyboard for b in row]


bot._inbox_link = lambda item: ""
bot.SLIDE_SERVER_BASE_URL = ""
asyncio.run(bot.cmd_inbox(NS(message=Message()), None))
check("/inbox is one message", len(chat), 1)
check("it offers the old piles, but not one recent stopped story", buttons(), ["inboxnext_", "inboxold_held", "inboxold_source"])
got = tap("inboxnext_")
check("the first card replaces it", (got[0], got[1].startswith("📥 1 of 10 · reel #")), ("deleted", True))
check("and is the first item", "Before autopublish" in got[1], True)
got = tap(f"kill_{draft}", "📥 3 of 10 · draft")
check("killing one confirms, then shows the next", ("killed" in got[0], got[1], "Held with a draft" in got[2]), (True, "deleted", True))
check("a story with a draft can be published", f"approve_{written}" in buttons(), True)
got = tap(f"inboxnext_held:{written}", "📥")
check("Later moves on without deciding", ("Held 40" in got[1], db.get_run(written)["status"]), (True, "hold"))
check("a story that was never written cannot be published", any(b.startswith("approve") for b in buttons()), False)
check("a tap on an old card does not start the inbox", len(tap(f"kill_{held[0]}", "📰 New story ready")), 1)
got = tap("inboxold_held")
check("clearing names every item first", ("Held 40" in got[0], db.get_run(held[2])["status"]), (True, "held"))
token = buttons()[0]
check("and clears on the second tap", (tap(token), db.get_run(held[2])["status"]), (["Cleared 2."], "expired"))
check("with an undo", (tap(buttons()[0]), db.get_run(held[2])["status"]), (["Put back 2."], "held"))
names = lambda status: [r["name"] for r in inbox._rows(f"SELECT name FROM source_proposals WHERE status = '{status}' ORDER BY id")]
check("a source suggested before is not stored again", db.save_proposal("TRIBUNAL", "", "", "", "", "", 1, ""), None)
token = inbox.offer_clear("source", inbox.old("source", inbox.items()))
check("clearing sources clears the repeats too", (inbox.clear(token), names("pending")), (4, []))
inbox.undo(token)
tribunal = next(i for i in inbox.items() if i["title"] == "Tribunal")
tap(f"skipsrc_{tribunal['id']}", "📥")
check("skipping one skips its repeats", names("pending"), ["Feed"])
dig = db.create_dig(title="Old dig", question="q")
db.update_dig(dig, status="ready-to-write")
check("an investigation ready to write is in the inbox", [i["key"] for i in inbox.items() if i["kind"] == "dig"], [f"dig:{dig}"])
tap(f"digpark_{dig}", "📥")
check("and can be parked from it", (db.get_dig(dig)["status"], [i for i in inbox.items() if i["kind"] == "dig"]), ("parked", []))
db.update_dig(dig, status="ready-to-write")
orch.promote_dig(dig)
check("one already sent to be written is not waiting", [i for i in inbox.items() if i["kind"] == "dig"], [])
flagged = run("Published over the reviewer", "published")
db.update_run(flagged, review_text="Verdict: Hold")
sql("INSERT INTO carousel_runs (run_id, status) VALUES (?, 'pending_review')", flagged)
from engine.distribution.gate import social_blocked                  # noqa: E402
check("a carousel the sweep refuses to post is in the inbox",
      (social_blocked(db.get_run(flagged)), [i["title"] for i in inbox.items() if i["kind"] == "carousel"]), (True, ["Published over the reviewer"]))
last = run("Old card", "pending_human", draft="text")


async def old_card():
    async def noop(*a, **k):
        pass
    old = NS(chat=Message())                                            # what Telegram gives for an old message
    await bot.button_callback(NS(callback_query=NS(data=f"kill_{last}", message=old, answer=noop, edit_message_reply_markup=noop)), None)
asyncio.run(old_card())
check("a tap on a very old card still works", db.get_run(last)["status"], "killed")
db.kv_set("promote_dig_id", "999")
check("a second investigation waits its turn", "Try again" in tap(f"digpromote_{dig}")[0], True)
check("every button fits Telegram's 64 bytes", all(len(b) <= 64 for b in [token, f"inboxnext_longform:{10**9}"]), True)

print()
if fails:
    print(f"{len(fails)} FAILED: {', '.join(fails)}")
    sys.exit(1)
print("all quiet-Telegram cases pass")
