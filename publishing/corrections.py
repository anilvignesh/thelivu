"""Correct a published story in the open (CHARTER.md §6).

One path for every correction: the text is fixed on the story itself and a dated
note saying what changed goes on that story and in the public log, together. A
human writes the note and the fix; no model is involved.
"""
from publishing.parser import extract_headline
from shared.db import get_run, save_correction


class CorrectionError(ValueError):
    """The correction was refused. The message is written for the owner."""


def record(run_id, note, new_text=None, base_text=None):
    """Record one correction and return its id.

    note: what changed, shown to readers (inline markdown allowed).
    new_text: the story's full corrected draft, or None when only a note is needed.
    base_text: the draft the editor started from, required with new_text. If the
    story has changed since, the correction is refused rather than overwriting it.
    """
    note = note.strip() if isinstance(note, str) else ""
    if not note:
        raise CorrectionError("Say what changed. A correction without a note is a silent edit.")
    run = get_run(run_id)
    if not run:
        raise CorrectionError(f"There is no run #{run_id}.")
    if run["status"] != "published" or not run.get("draft_text"):
        raise CorrectionError(f"Run #{run_id} is not published, so edit its draft instead.")
    current = run["draft_text"]
    if new_text is None:
        new_text = current
    elif not isinstance(new_text, str) or not new_text.strip():
        raise CorrectionError("The corrected story is empty.")
    elif base_text != current:
        raise CorrectionError("The story changed while you were editing. Reopen it and try again.")
    cid = save_correction(run_id, extract_headline(new_text), note, current, new_text)
    if cid is None:
        raise CorrectionError("The story changed while you were editing. Reopen it and try again.")
    return cid
