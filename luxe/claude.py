"""Runs one agent task with Claude Code and reads what it says about usage limits.

Read on 24 December 2026, code.claude.com/docs/en/headless, /errors, /agent-sdk/typescript, and checked with a live call (2.1.357):
- `claude -p --output-format stream-json --verbose` sends `rate_limit_event` with rate_limit_info: status allowed | allowed_warning |
  rejected, resetsAt (Unix seconds), rateLimitType, isUsingOverage, and unifiedWindows.five_hour / .seven_day {utilization, resetsAt, status}.
- A run stopped by a limit still has subtype "success"; is_error is true, and the assistant message carries error "rate_limit".
CLAUDE_CODE_RETRY_WATCHDOG is not used: it would keep a process open for hours. The task is saved and started again instead."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from luxe.config import LIMITS, STAGING


@dataclass
class Reply:
    ok: bool = False
    text: str = ""
    data: dict | None = None
    error: str = ""
    limited: bool = False
    limit_kind: str | None = None
    resets_at: float | None = None
    usd: float = 0.0
    tokens: int = 0
    windows: dict = field(default_factory=dict)      # {"five_hour": {"utilization", "resetsAt"}, "seven_day": {...}}
    owner: bool = False                              # no other answer of Claude can help: a person has to act
    trouble: str = ""                                # down | slow | signed_out: Claude's fault, not the task's


# -- not available, which is something else than a limit ------------------------------------------------------
_DOWN = re.compile(r"overloaded|internal server error|service unavailable|bad gateway|gateway time-?out|connection (?:error|refused|reset|closed)|unable to connect|fetch failed|"
                   r"ENOTFOUND|ECONNRE|ETIMEDOUT|EAI_AGAIN|API Error: 5\d\d|network error", re.I)
_OUT = re.compile(r"please run /login|not logged in|invalid (?:api key|authentication)|oauth token (?:has )?(?:expired|revoked)|authentication_error", re.I)


def trouble(error: str, status: int | None = None) -> str:
    if status == 401 or _OUT.search(error):
        return "signed_out"
    return "down" if (status or 0) >= 500 or _DOWN.search(error) else ""


def sentence(limit: dict) -> str:
    """One sentence for the owner about the row claude_limit. Empty when all is well."""
    if not limit.get("paused"):
        return ""
    at = f" It tries again at {time.strftime('%H:%M', time.localtime(limit['next_try']))}." if limit.get("next_try") else ""
    return {"down": "Claude does not answer right now. Nothing is lost." + at, "slow": "Claude is very slow right now. Nothing is lost." + at,
            "signed_out": "Claude is signed out. Open Terminal, type claude, press Return and sign in. The work then goes on by itself.",
            }.get(limit.get("kind") or "", "The Claude limit is used up. Nothing is lost and nothing is bought." + (at.replace("tries again", "goes on") if limit.get("resets_at") else at))


# -- how long a task is --------------------------------------------------------------------------------------
class TooLong(ValueError):
    """Even the shortest honest form of this task does not fit."""


def tokens(text: str) -> int:
    """An estimate on the high side: about 3.3 English letters for one token, and Telugu or Hindi letters count nearly one each."""
    plain = sum(ch < "\u0250" for ch in text)
    return int(plain / 3.3 + (len(text) - plain) * .9) + 1


FIXED, CUT = ("rules", "script", "comments", "task"), ("history", "outside", "notes")     # CUT is the order in which material is shortened


@dataclass
class Part:
    """One part of a prompt. kind: rules, script, comments and task are never shortened. history goes first, oldest item first; then outside material, then notes, from their end."""
    kind: str
    items: list[str]                                 # history: the oldest first
    title: str = ""

    def text(self) -> str:
        return "\n".join([*([self.title] if self.title else []), *self.items])


def fit(parts: list[Part], most: int | None = None) -> str:
    """The prompt as text, shortened in the fixed order until it fits. What was left out is said in the prompt, so that no agent takes a part for the whole."""
    most = most or LIMITS["prompt_most_tokens"]
    if bad := [p.kind for p in parts if p.kind not in FIXED + CUT]:
        raise ValueError(f"unknown part: {bad}")
    parts = [Part(p.kind, list(p.items), p.title) for p in parts]
    gone: dict[int, int] = {}

    def whole() -> str:
        return "\n\n".join(p.text() + (f"\n({gone[n]} {'older ' if p.kind == 'history' else ''}item(s) left out, because there was no room)" if n in gone else "")
                           for n, p in enumerate(parts) if p.items or n in gone or p.title)
    over = tokens(whole()) - most
    for k in CUT:
        for n, p in enumerate(parts):
            while over > 0 and p.kind == k and p.items:
                over -= tokens(p.items.pop(0 if k == "history" else -1))
                gone[n] = gone.get(n, 0) + 1
                if over <= 0:                        # the estimate of the parts differs a little from the whole
                    over = tokens(whole()) - most
    if tokens(text := whole()) > most:
        raise TooLong(f"This task is too long for Claude, about {tokens(text):,} tokens where {most:,} are allowed. The rules, the script and your comments are never shortened.")
    return text


# -- what an agent may touch ---------------------------------------------------------------------------------
WEB, FILES = {"WebSearch", "WebFetch"}, {"Read"}


def tools_problem(tools: str) -> str:
    """An agent that reads strangers' pages must not see files too: it could be talked into carrying them out."""
    want = {t.strip() for t in tools.split(",") if t.strip()}
    if want - WEB - FILES:
        return f"An agent may not use {', '.join(sorted(want - WEB - FILES))}."
    return "An agent may read files or the web, never both." if want & WEB and want & FILES else ""


# -- who is asking, for the trace of a film ------------------------------------------------------------------
_here = threading.local()
sink: Callable[[dict], None] | None = None           # set by the app: gets one line for each call


def forget(film_id: int | None = None, step_id: int | None = None, hint: str = "") -> None:
    """Called by the runner before each step. hint: what was wrong with the last try of an agent, so that this one is different."""
    _here.trouble, _here.film, _here.step, _here.hint = "", film_id, step_id, hint


def unhint() -> None:
    _here.hint = ""


def last_trouble() -> str:
    """The trouble of the last call in this thread. A work step turns a bad answer into its own error, so the runner looks here."""
    return getattr(_here, "trouble", "")


def read(lines) -> Reply:
    r, rejected = Reply(error="Claude gave no answer"), None
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        t = d.get("type")
        if t == "rate_limit_event":
            i = d.get("rate_limit_info") or {}
            r.windows = i.get("unifiedWindows") or r.windows
            # isUsingOverage: the plan is used up and paid credits are running. The owner never wants that.
            if i.get("status") == "rejected" or i.get("isUsingOverage"):
                rejected = i
        elif t == "assistant" and d.get("error") == "rate_limit":
            r.limited = True
        elif t == "result":
            r.ok, r.text = not d.get("is_error"), d.get("result") or ""
            r.data = d.get("structured_output")
            r.usd = d.get("total_cost_usd") or 0.0
            u = d.get("usage") or {}
            r.tokens = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
            r.error = "" if r.ok else (r.text or str(d.get("errors") or d.get("terminal_reason") or "unknown error"))
            r.limited = r.limited or (not r.ok and d.get("api_error_status") == 429)
            r.trouble = "" if r.ok or r.limited else trouble(r.error, d.get("api_error_status"))
    if rejected and (not r.ok or rejected.get("isUsingOverage")):
        r.limited = True
    if r.limited:
        i = rejected or {}
        r.limit_kind = i.get("rateLimitType") or next((k for k, w in r.windows.items() if w.get("status") == "rejected"), None)
        r.resets_at = i.get("resetsAt") or (r.windows.get(r.limit_kind or "") or {}).get("resetsAt")
    return r


def run(prompt: str, *, schema: dict | None = None, model: str = "sonnet", tools: str = "", timeout: float = 1800, cwd=None) -> Reply:
    t = time.time()
    if hint := getattr(_here, "hint", ""):
        prompt += f"\n\nThe last try of this task could not be used: {hint}\nDo it differently this time, so that this does not happen again."
    if why := tools_problem(tools):
        r = Reply(error=why, owner=True)
    elif STAGING:
        r = Reply(error="This is the test copy. It does not use Claude.", owner=True)
    elif (n := tokens(prompt)) > LIMITS["prompt_most_tokens"]:
        r = Reply(error=f"This task is too long for Claude, about {n:,} tokens where {LIMITS['prompt_most_tokens']:,} are allowed.", owner=True)
    else:
        r = _run(prompt, schema, model, tools, timeout, cwd)
    _here.trouble = r.trouble
    if sink:
        try:
            sink({"at": t, "film_id": getattr(_here, "film", None), "step_id": getattr(_here, "step", None), "model": model, "tokens": r.tokens, "usd": r.usd,
                  "seconds": round(time.time() - t, 1), "ok": r.ok, "error": r.error[:300]})
        except Exception:  # noqa: BLE001 - counting must never cost an answer
            pass
    return r


def _run(prompt: str, schema: dict | None, model: str, tools: str, timeout: float, cwd) -> Reply:
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--tools", tools, "--safe-mode",
           "--no-session-persistence", "--permission-prompts", "none"]
    if tools:
        cmd += ["--allowedTools", tools]
    if "Read" in tools:                              # the keys lie in the project folder
        cmd += ["--disallowedTools", "Read(**/.env),Read(**/.env.*)"]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    # no API key may reach the agent: with one set, runs would be billed instead of using the owner's plan
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_RETRY_WATCHDOG")}
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    except subprocess.TimeoutExpired:
        return Reply(error="Claude took too long", trouble="slow")
    except OSError as e:
        return Reply(error=f"Claude could not be started: {e}")
    r = read(p.stdout.splitlines())
    if r.error == "Claude gave no answer" and p.stderr.strip():
        r.error = p.stderr.strip()[-300:]
        r.trouble = trouble(r.error)
    if schema and r.ok and r.data is None:
        r.ok, r.error = False, "Claude's answer did not have the agreed shape"
    return r


def probe() -> Reply:
    """The smallest possible task, to see whether a limit is over."""
    return run("Reply with the single word ok.", model="haiku", timeout=120)
