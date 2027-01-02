"""The model loop: one conversation, a few tools, a spending limit it cannot pass."""
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext

import anthropic

log = logging.getLogger("research")

# USD per million tokens: fresh input, output, cache read. platform.claude.com, 2027-01-02.
# Cache writes cost 1.25x fresh input.
PRICE = {
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-opus-5-6": (4.0, 20.0, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
HAIKU_LONG = 100_000      # above this prompt size Haiku 5.5 costs five times as much


OUTAGE = "Claude API error"  # how a Stopped reason begins when the service, not the work, failed


class Stopped(RuntimeError):
    """The run ended without a finished answer. The reason is the message."""


class Spend:
    """What has been spent against a limit. A stage's spend also counts against its `parent`."""

    def __init__(self, limit_usd, parent=None):
        self.limit, self.usd, self.by, self.parent = limit_usd, 0.0, {}, parent
        self.closing = False                                # true once it is time to wrap up
        self.blocked = ""                                   # why the account cannot be used at all, or ''
        self.held = 0.0                                     # set aside for calls now running
        self._lock = threading.Lock()

    def add(self, label, usd):
        with self._lock:
            self.usd += usd
            self.by[label] = round(self.by.get(label, 0) + usd, 6)
        if self.parent:
            self.parent.add(label, usd)

    def tokens(self, model, usage):
        fresh, out, read = PRICE[model]
        size = {k: getattr(usage, k, 0) or 0 for k in (
            "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
        prompt = sum(size.values()) - size["output_tokens"]
        mult = 5 if "haiku" in model and prompt > HAIKU_LONG else 1
        self.add(model, mult * (
            size["input_tokens"] * fresh + size["cache_creation_input_tokens"] * fresh * 1.25
            + size["cache_read_input_tokens"] * read + size["output_tokens"] * out) / 1e6)

    def room(self, worst):
        return (not self.blocked and self.usd + self.held + worst <= self.limit
                and (not self.parent or self.parent.room(worst)))

    @contextmanager
    def hold(self, worst):
        """Set the most a call can cost aside while it runs, so that calls made at once cannot
        each count on the same money."""
        with self._lock:
            if self.blocked or self.usd + self.held + worst > self.limit:
                raise Stopped(self.stop_reason())
            self.held += worst
        try:
            with self.parent.hold(worst) if self.parent else nullcontext():
                yield
        finally:
            with self._lock:
                self.held -= worst

    def block(self, reason):
        self.blocked = reason
        if self.parent:
            self.parent.block(reason)

    def stop_reason(self):
        return self.blocked or f"spending limit: ${self.usd:.2f} of ${self.limit:.2f} used"


def tokens_in(text):
    """A high guess. Indian scripts take about a token a character."""
    plain = sum(c < "\u0250" for c in text)
    return plain / 3 + len(text) - plain


def worst_cost(model, prompt_tokens, max_tokens):
    """The most a call can cost: nothing read from the cache, and a full-length answer."""
    fresh, out, _ = PRICE[model]
    mult = 5 if "haiku" in model and prompt_tokens > HAIKU_LONG else 1
    return mult * (prompt_tokens * fresh * 1.25 + max_tokens * out) / 1e6


def create(client, spend, worst, **kw):
    """One Claude call, paid for, that starts only if `worst` USD is free. Any API failure becomes
    Stopped; the SDK has already retried it.

    No credit or a refused key also blocks the spend, so that nothing else is started on it.
    """
    with spend.hold(worst):
        try:
            r = client.messages.create(**kw)
        except anthropic.APIError as e:
            reason = f"{OUTAGE}: {type(e).__name__}: {str(e)[:200]}"
            if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)) or \
                    "credit balance" in str(e).lower():
                spend.block(reason)
            raise Stopped(reason) from e
        spend.tokens(kw["model"], r.usage)
    return r


def text_of(response):
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def run(client, model, effort, system, user, tools, handlers, spend, *,
        done, max_turns=40, max_tokens=8_000):
    """Drive one conversation until `done()` is true or the model stops calling tools.

    `handlers[name](**input)` returns the tool's text, or raises ValueError with a correction
    for the model. History is only ever appended to: Claude 5.6 models refuse a conversation
    whose earlier turns were edited. Returns the model's last text.
    """
    messages = [{"role": "user", "content": user}]
    nudged, too_long = False, 0
    last_in = tokens_in(system + user + json.dumps(tools))
    for _ in range(max_turns):
        worst = worst_cost(model, last_in, max_tokens)
        r = create(client, spend, worst, model=model, max_tokens=max_tokens, system=system, tools=tools,
                   messages=messages, cache_control={"type": "ephemeral"}, output_config={"effort": effort})
        last_in = sum(getattr(r.usage, k, 0) or 0 for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        if r.stop_reason == "max_tokens" and too_long < 2:
            # Its calls may be cut in half, so the answer is dropped and asked for again in smaller parts.
            too_long += 1
            messages.append({"role": "user", "content": "Your last answer was too long and was lost. Nothing in "
                             "it was saved. Carry on, with at most three tool calls in a turn."})
            continue
        messages.append({"role": "assistant", "content": r.content})

        if r.stop_reason == "end_turn":
            if done() or nudged:
                return text_of(r)
            nudged = True
            messages.append({"role": "user", "content": "You have not called `finish`. Record anything "
                             "still missing, then call it."})
            continue
        if r.stop_reason != "tool_use":
            raise Stopped(f"the model stopped early: {r.stop_reason}")

        calls = [b for b in r.content if b.type == "tool_use"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda b: _call(handlers, b) if b.name != "finish" else None, calls))
        # `finish` runs last, and not past a claim or verdict that was refused beside it.
        refused = any(r_ and r_["content"].startswith("Rejected") and b.name not in ("search", "read")
                      for b, r_ in zip(calls, results))
        results = [r_ or (_call(handlers, b) if not refused else {
            "type": "tool_result", "tool_use_id": b.id, "is_error": True,
            "content": "Rejected: another call in this turn was refused. Correct it first, then finish."})
            for b, r_ in zip(calls, results)]
        for r_ in results:
            last_in += tokens_in(r_["content"])
        content = list(results)
        # Warn while there is still money for several ordinary turns, which cost far less than the worst case.
        if not spend.closing and not spend.room(worst * 2.5):
            spend.closing = True
            content.append({"type": "text", "text": "Budget note from the operator: most of the budget is "
                            "used and search is now closed. Record what the evidence already supports, list the "
                            "rest as gaps, and call `finish`."})
        messages.append({"role": "user", "content": content})
        if done():
            return text_of(r)
    raise Stopped(f"no finish after {max_turns} turns")


def _call(handlers, block):
    out = {"type": "tool_result", "tool_use_id": block.id}
    try:
        return {**out, "content": handlers[block.name](**(block.input or {})) or "ok"}
    except (ValueError, TypeError, KeyError) as e:          # bad input: tell the model, carry on
        return {**out, "content": f"Rejected: {e}", "is_error": True}
    except Exception as e:                                  # noqa: BLE001 - a site or search outage
        log.warning("%s failed: %s", block.name, e)
        return {**out, "content": f"Failed: {type(e).__name__}: {str(e)[:300]}", "is_error": True}


def ask_json(client, model, prompt, schema, spend, *, effort="low", max_tokens=8_000):
    """One question with a fixed answer shape. Returns None if no valid answer came back."""
    r = create(client, spend, worst_cost(model, tokens_in(prompt), max_tokens), model=model,
               max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}],
               output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    if r.stop_reason != "end_turn":
        return None
    try:
        return json.loads(text_of(r))
    except ValueError:
        return None


def obj(required=None, /, **props):
    """A JSON schema object. Every field is required unless a list of required names comes first."""
    return {"type": "object", "properties": props, "additionalProperties": False,
            "required": list(props) if required is None else required}


STR, BOOL = {"type": "string"}, {"type": "boolean"}


def arr(items):
    return {"type": "array", "items": items}


def enum(*values):
    return {"type": "string", "enum": list(values)}
