"""LangChain agent over the same tools. Answers without a citation are refused.

Citations are written as [doc_id p.N]; every one must name a page the tools returned.
"""

from __future__ import annotations

import json
import re
import time

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool

from slm import service
from slm.config import get_settings
from slm.extract.llm import BudgetExceeded, _log, spent_usd

SYSTEM = (
    "You answer questions about sovereign debt using only the tools. Cite every figure as "
    "[doc_id p.N] using the citation fields the tools return. If the tools do not support "
    "an answer, say so. Answer in English. Amounts in Senegal bulletins are billions of "
    "FCFA; Ghana tables are millions of US dollars."
)
# Accepts [doc p.N], [doc p N], (doc p.N) and "doc pN"; the page must still be one a tool
# returned for the answer to pass.
CITE = re.compile(r"\b([a-z]{2}_[a-z0-9_]+),? p(?:age)?\.? ?(\d+)")


def _tools() -> list[StructuredTool]:
    return [StructuredTool.from_function(fn) for fn in service.TOOLS]


def _cited_pages(obj) -> set[tuple[str, int]]:
    """Every (doc_id, page) a tool output points to, in dict or "doc p12" string form."""
    found = set()
    if isinstance(obj, dict):
        if obj.get("doc_id") and obj.get("page") is not None:
            found.add((obj["doc_id"], int(obj["page"])))
        for v in obj.values():
            found |= _cited_pages(v)
    elif isinstance(obj, str):
        found |= {(d, int(p)) for d, p in re.findall(r"\b([a-z]{2}_[a-z0-9_]+) pp?(\d+)", obj)}
    elif isinstance(obj, list):
        for v in obj:
            found |= _cited_pages(v)
    return found


def ask(question: str, max_steps: int = 6) -> dict:
    s = get_settings()
    llm = ChatAnthropic(
        model=s.llm_model,
        api_key=s.anthropic_api_key.get_secret_value(),
        base_url=s.anthropic_base_url,
        max_tokens=2000,
    )
    tools = {t.name: t for t in _tools()}
    model = llm.bind_tools(list(tools.values()))
    msgs = [SystemMessage(SYSTEM), HumanMessage(question)]
    seen: set[tuple[str, int]] = set()
    for _ in range(max_steps):
        if spent_usd() >= s.llm_budget_usd:
            raise BudgetExceeded("LLM budget reached")
        t0 = time.time()
        ai = model.invoke(msgs)
        u = ai.usage_metadata or {}
        usage = type(
            "U",
            (),
            {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)},
        )
        _log(
            "agent",
            usage,
            (usage.input_tokens * s.llm_price_in + usage.output_tokens * s.llm_price_out) / 1e6,
            time.time() - t0,
        )
        msgs.append(ai)
        if not ai.tool_calls:
            break
        for call in ai.tool_calls:
            out = tools[call["name"]].invoke(call["args"])
            seen |= _cited_pages(out)
            msgs.append(ToolMessage(json.dumps(out, default=str)[:12000], tool_call_id=call["id"]))
    answer = (
        ai.content
        if isinstance(ai.content, str)
        else "".join(b.get("text", "") for b in ai.content if isinstance(b, dict))
    )
    cites = {(d, int(p)) for d, p in CITE.findall(answer)}
    ok = bool(cites) and cites <= seen
    return {
        "question": question,
        "answer": answer
        if ok
        else "Refused: the draft answer had no citation to a page the tools returned.",
        "citations": sorted(cites),
        "valid": ok,
        "draft": answer,
    }


if __name__ == "__main__":
    import sys

    print(json.dumps(ask(" ".join(sys.argv[1:])), indent=1))
