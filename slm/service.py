"""One service layer behind the MCP server, the FastAPI app, the agent and the UI.

Every function returns plain JSON-ready data, and every figure carries a citation
(document id, page, URL). Queries take an as_of date and never read documents published
after it.
"""

from __future__ import annotations

import json
from datetime import date

from slm import db
from slm.config import EVAL, SENEGAL_CUTOFF
from slm.ingest.sources import BY_ID


def cite(doc_id: str, page: int | None) -> dict:
    d = BY_ID.get(doc_id)
    return {
        "doc_id": doc_id,
        "page": page,
        "title": d.title if d else doc_id,
        "url": d.url if d else None,
        "published": str(d.published) if d else None,
    }


NAMES = {"GHANA": "GHA", "SENEGAL": "SEN", "SÉNÉGAL": "SEN"}


def _cc(country: str) -> str:
    """Accept ISO3 codes or English country names."""
    c = country.strip().upper()
    return NAMES.get(c, c)


def _as_of(as_of: str | None) -> date:
    return date.fromisoformat(as_of) if as_of else date.today()


def get_debt_stack(country: str, as_of: str | None = None, limit: int = 200) -> list[dict]:
    """Liability records for a country, from documents published before as_of."""
    df = db.query_df(
        "select liability_id, creditor_raw, creditor_type, instrument, as_of as period_end, "
        "outstanding, committed, interest_rate, maturity_date, doc_id, page_no, quote "
        "from liabilities where country=%s and published < %s order by doc_id, page_no "
        "limit %s",
        (_cc(country), _as_of(as_of), limit),
    )
    out = []
    for r in df.itertuples():
        q = json.loads(r.quote or "{}")
        out.append(
            {
                "liability_id": r.liability_id,
                "creditor": r.creditor_raw,
                "creditor_type": r.creditor_type,
                "period_end": str(r.period_end),
                "amount": r.outstanding if r.outstanding is not None else r.committed,
                "metric": q.get("metric"),
                "unit": q.get("unit"),
                "printed_as": q.get("amount_text"),
                "citation": cite(r.doc_id, r.page_no),
            }
        )
    return out


def explain_liability(liability_id: str) -> dict:
    """One liability record with the source text around its printed amount."""
    df = db.query_df("select * from liabilities where liability_id=%s", (liability_id,))
    if df.empty:
        return {"error": f"no liability {liability_id}"}
    r = df.iloc[0]
    page = db.query_df(
        "select text from pages where doc_id=%s and page_no=%s", (r.doc_id, int(r.page_no))
    )
    q = json.loads(r.quote or "{}")
    text = page.text[0] if not page.empty else ""
    at = text.find(q.get("amount_text", "\u0000"))
    snippet = text[max(0, at - 120) : at + 60] if at >= 0 else ""
    return {
        "liability_id": liability_id,
        "creditor": r.creditor_raw,
        "amount": r.outstanding if r.outstanding is not None else r.committed,
        "unit": q.get("unit"),
        "period_end": str(r.as_of),
        "source_snippet": snippet,
        "citation": cite(r.doc_id, int(r.page_no)),
    }


def _result(name: str) -> dict:
    p = EVAL / "results" / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else {"error": f"run eval to create {name}"}


def find_discrepancies(country: str = "SEN") -> dict:
    """Creditor-group gaps between what known commitments imply and what was reported."""
    if _cc(country) != "SEN":
        return {"error": "the loan-level deep dive covers Senegal in version 1"}
    r = _result("senegal_backtest")
    for g in r.get("groups", []):
        g["citations"] = [cite(d, p) for d, p, _ in g.get("evidence", [])]
    return r


def explain_creditor_gap(group: str) -> dict:
    """Gap detail for one Senegal creditor group.

    group is one of multilateral, bilateral, export_credit, commercial.
    """
    r = find_discrepancies("SEN")
    for g in r.get("groups", []):
        if g["group"] == group:
            return g
    return {
        "error": f"unknown group {group}; use one of multilateral, bilateral, "
        "export_credit, commercial"
    }


def estimate_unmapped_debt(country: str = "SEN") -> dict:
    """Total implied-minus-reported debt across creditor groups (a lower bound)."""
    r = find_discrepancies(country)
    if "groups" not in r:
        return r
    gaps = [g["gap_lower_bound"] for g in r["groups"]]
    return {
        "unit": r["unit"],
        "implied_minus_reported_bn_fcfa": round(sum(gaps), 1),
        "positive_gaps_only_bn_fcfa": round(sum(x for x in gaps if x > 0), 1),
        "note": "Lower bound: commitments for 2022 Q2 to Q4 and 2023 H2 were not published.",
        "as_of": str(SENEGAL_CUTOFF),
    }


def compare_sources(creditor: str) -> list[dict]:
    """Every record for a creditor name (substring match) across documents and periods."""
    df = db.query_df(
        "select liability_id, creditor_raw, as_of, coalesce(outstanding, committed) amount, "
        "doc_id, page_no from liabilities where creditor_raw ilike %s order by as_of",
        (f"%{creditor}%",),
    )
    return [
        {
            "liability_id": r.liability_id,
            "creditor": r.creditor_raw,
            "period_end": str(r.as_of),
            "amount": r.amount,
            "citation": cite(r.doc_id, int(r.page_no)),
        }
        for r in df.itertuples()
    ]


def propose_restructuring_scope(country: str = "GHA") -> dict:
    """Which liabilities fall in the restructuring, with the rule and reason for each (Ghana)."""
    if _cc(country) != "GHA":
        return {"error": "restructuring scope is demonstrated on Ghana only"}
    out = _result("ghana").get("scope", {})
    out["citations"] = [
        cite("gh_apdr_2023", 34),
        cite("gh_apdr_2023", 36),
        cite("gh_apdr_2024", 22),
        cite("gh_apdr_2024", 82),
    ]
    return out


def run_comparability_check(country: str = "GHA") -> dict:
    """Present-value recovery per creditor group under the restructuring terms (Ghana)."""
    if _cc(country) != "GHA":
        return {"error": "comparability is demonstrated on Ghana only"}
    out = _result("ghana").get("comparability", {})
    out["citations"] = [cite("gh_debtjustice_2024", p) for p in (1, 2, 3)] + [
        cite("gh_apdr_2024", 22)
    ]
    return out


def get_screen_score(country: str) -> dict:
    """Tier 1 reporting-risk signals for a country, last five years."""
    from slm.screen.tier1 import panel, signals

    s = signals(panel()).dropna(subset=["score"])
    s = s[s.country == _cc(country)].sort_values("year").tail(5)
    return {
        "country": country.upper(),
        "edition": "live IDS API (revised data)",
        "rows": s.round(3).to_dict("records"),
        "note": "Backtests need the pre-revision IDS edition; see README.",
    }


TOOLS = [
    get_debt_stack,
    find_discrepancies,
    explain_liability,
    explain_creditor_gap,
    compare_sources,
    estimate_unmapped_debt,
    propose_restructuring_scope,
    run_comparability_check,
    get_screen_score,
]
