"""Claude client with an on-disk cache, a cost log, and a hard budget guard."""

from __future__ import annotations

import csv
import hashlib
import json
import time
from datetime import datetime

import anthropic

from slm.config import CACHE, RUNS, get_settings

COST_LOG = RUNS / "costs.csv"


class BudgetExceeded(RuntimeError):
    pass


def spent_usd() -> float:
    if not COST_LOG.exists():
        return 0.0
    with COST_LOG.open() as f:
        return sum(float(r["usd"]) for r in csv.DictReader(f))


def _log(tag: str, usage, usd: float, seconds: float) -> None:
    RUNS.mkdir(exist_ok=True)
    new = not COST_LOG.exists()
    with COST_LOG.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "tag", "input_tokens", "output_tokens", "usd", "seconds"])
        w.writerow(
            [
                datetime.now().isoformat(timespec="seconds"),
                tag,
                usage.input_tokens,
                usage.output_tokens,
                f"{usd:.5f}",
                f"{seconds:.1f}",
            ]
        )


def call_tool(tag: str, system: str, user: str, tool: dict, max_tokens: int = 8000) -> dict:
    """Force one tool call and return its input. Cached by a hash of the full request."""
    s = get_settings()
    key = hashlib.sha256(json.dumps([s.llm_model, system, user, tool], sort_keys=True).encode())
    path = CACHE / "llm" / f"{key.hexdigest()}.json"
    if path.exists():
        return json.loads(path.read_text())
    if spent_usd() >= s.llm_budget_usd:
        raise BudgetExceeded(f"LLM budget of ${s.llm_budget_usd} reached")
    client = anthropic.Anthropic(
        api_key=s.anthropic_api_key.get_secret_value(), base_url=s.anthropic_base_url
    )
    t0 = time.time()
    system = system + f"\nRespond only by calling the {tool['name']} tool exactly once."
    msg = client.messages.create(
        model=s.llm_model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        # This model rejects forced tool choice, so the system prompt requires the call.
        tools=[tool],
        tool_choice={"type": "auto"},
    )
    u = msg.usage
    usd = (u.input_tokens * s.llm_price_in + u.output_tokens * s.llm_price_out) / 1e6
    _log(tag, u, usd, time.time() - t0)
    if msg.stop_reason == "max_tokens":
        raise RuntimeError(f"{tag}: output truncated at {max_tokens} tokens; narrow the request")
    calls = [b.input for b in msg.content if b.type == "tool_use"]
    if not calls:
        raise RuntimeError(f"{tag}: model returned no {tool['name']} call")
    out = calls[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out))
    return out
