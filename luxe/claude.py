"""Runs one agent task with Claude Code and reads what it says about usage limits.

Read on 24 December 2026, code.claude.com/docs/en/headless, /errors, /agent-sdk/typescript, and checked with a live call (2.1.357):
- `claude -p --output-format stream-json --verbose` sends `rate_limit_event` with rate_limit_info: status allowed | allowed_warning |
  rejected, resetsAt (Unix seconds), rateLimitType, isUsingOverage, and unifiedWindows.five_hour / .seven_day {utilization, resetsAt, status}.
- A run stopped by a limit still has subtype "success"; is_error is true, and the assistant message carries error "rate_limit".
CLAUDE_CODE_RETRY_WATCHDOG is not used: it would keep a process open for hours. The task is saved and started again instead."""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field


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
    if rejected and (not r.ok or rejected.get("isUsingOverage")):
        r.limited = True
    if r.limited:
        i = rejected or {}
        r.limit_kind = i.get("rateLimitType") or next((k for k, w in r.windows.items() if w.get("status") == "rejected"), None)
        r.resets_at = i.get("resetsAt") or (r.windows.get(r.limit_kind or "") or {}).get("resetsAt")
    return r


def run(prompt: str, *, schema: dict | None = None, model: str = "sonnet", tools: str = "", timeout: float = 1800, cwd=None) -> Reply:
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--tools", tools, "--safe-mode",
           "--no-session-persistence", "--permission-prompts", "none"]
    if tools:
        cmd += ["--allowedTools", tools]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    # no API key may reach the agent: with one set, runs would be billed instead of using the owner's plan
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_RETRY_WATCHDOG")}
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    except subprocess.TimeoutExpired:
        return Reply(error="Claude took too long")
    except OSError as e:
        return Reply(error=f"Claude could not be started: {e}")
    r = read(p.stdout.splitlines())
    if r.error == "Claude gave no answer" and p.stderr.strip():
        r.error = p.stderr.strip()[-300:]
    if schema and r.ok and r.data is None:
        r.ok, r.error = False, "Claude's answer did not have the agreed shape"
    return r


def probe() -> Reply:
    """The smallest possible task, to see whether a limit is over."""
    return run("Reply with the single word ok.", model="haiku", timeout=120)
