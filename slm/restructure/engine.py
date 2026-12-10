"""Restructuring scope engine and comparability-of-treatment calculator (Ghana).

Scope rules encode Common Framework practice. Each decision carries a rule id and reason.
The calculator values restructuring terms in present-value terms with a 5% discount rate,
the rate Debt Justice used, discounting annual flows to end-2022.
"""

from __future__ import annotations

import json
import re

from slm import db
from slm.config import EVAL

RULES = {
    "R1": (
        "out",
        "Multilateral lenders and the IMF have preferred creditor status and are "
        "excluded from Common Framework treatments.",
    ),
    "R2": (
        "in",
        "Official bilateral creditors are treated through the Official Creditor "
        "Committee under the Common Framework.",
    ),
    "R3": ("in", "Eurobonds are restructured through a bond exchange."),
    "R4": (
        "special",
        "Eurobond with a partial guarantee from a multilateral lender: in the "
        "exchange, but the guaranteed portion needs a separate treatment so the "
        "guarantor's preferred status is not undermined.",
    ),
    "R5": ("in", "Other external commercial loans are treated on comparable terms."),
}

# Instrument terms that tables do not carry, each with its source.
TERMS = {
    "Eurobond Oct-30 10.75%": {
        "guarantee": "World Bank (IDA) partial credit guarantee",
        "source": "gh_apdr_2024 p82 lists IDA-guaranteed Eurobond interest payments; Lazard, "
        "'Anatomy of a Restructuring: The World Bank Ghana 2030 Partially Guaranteed "
        "Eurobond' (Oct 2025) identifies the bond",
    },
}


def ghana_liabilities() -> list[dict]:
    cat = db.query_df(
        "select liability_id, creditor_raw, outstanding, doc_id, page_no from liabilities "
        "where doc_id='gh_apdr_2023' and page_no=34 and as_of='2022-12-31'"
    )
    v = {r.creditor_raw: r for r in cat.itertuples()}
    out = [
        {
            "name": "Multilateral",
            "type": "multilateral",
            "usd_m": v["Multilateral"].outstanding,
            "cite": "[gh_apdr_2023 p.34]",
        },
        {
            "name": "Paris Club",
            "type": "bilateral",
            "usd_m": v["Paris Club"].outstanding,
            "cite": "[gh_apdr_2023 p.34]",
        },
        {
            "name": "Non-Paris Club",
            "type": "bilateral",
            "usd_m": v["Non-Paris Club"].outstanding,
            "cite": "[gh_apdr_2023 p.34]",
        },
        {
            "name": "Commercial loans (excluding Eurobonds)",
            "type": "commercial_loan",
            "usd_m": round(v["Commercial"].outstanding - v["o/w ICM"].outstanding, 1),
            "cite": "[gh_apdr_2023 p.34] (Commercial minus o/w ICM)",
        },
    ]
    bonds = db.query_df(
        "select creditor_raw, outstanding from liabilities where doc_id='gh_apdr_2023' "
        "and page_no=36 and creditor_raw like 'Eurobond %%' order by liability_id"
    )
    for b in bonds.itertuples():
        out.append(
            {
                "name": b.creditor_raw,
                "type": "bond",
                "usd_m": b.outstanding,
                "cite": "[gh_apdr_2023 p.36]",
                **TERMS.get(b.creditor_raw, {}),
            }
        )
    return out


def classify(item: dict) -> dict:
    t = item["type"]
    rule = (
        "R1"
        if t == "multilateral"
        else "R2"
        if t == "bilateral"
        else ("R4" if item.get("guarantee") else "R3")
        if t == "bond"
        else "R5"
    )
    scope, reason = RULES[rule]
    return {**item, "scope": scope, "rule": rule, "reason": reason}


def bond_key(name: str) -> str:
    return re.match(r"Eurobond \w{3}-\d{2}", name).group(0)


def scope_eval() -> dict:
    """Compare the engine with the actual perimeter.

    Bonds: the exchange list in gh_apdr_2024 p22. Categories: Ghana's treatment covered
    official bilateral and external commercial debt and excluded multilaterals (gh_apdr_2023
    and the Debt Justice analysis); the guaranteed 2030 bond was exchanged (p22) under the
    special treatment Lazard's paper describes.
    """
    decided = [classify(i) for i in ghana_liabilities()]
    exchanged = (
        db.query_df(
            "select creditor_raw from liabilities where doc_id='gh_apdr_2024' and page_no=22 "
            "and creditor_raw like 'Eurobond %%'"
        )
        .creditor_raw.map(bond_key)
        .tolist()
    )
    truth = {"multilateral": "out", "bilateral": "in", "commercial_loan": "in"}
    rows, correct = [], 0
    for d in decided:
        if d["type"] == "bond":
            in_exchange = bond_key(d["name"]) in exchanged
            want = ("special" if d.get("guarantee") else "in") if in_exchange else "out"
        else:
            want = truth[d["type"]]
        ok = d["scope"] == want
        correct += ok
        rows.append({**d, "expected": want, "correct": ok})
    bonds = [r for r in rows if r["type"] == "bond"]
    return {
        "items": len(rows),
        "accuracy": round(correct / len(rows), 3),
        "bond_recall": round(
            sum(bond_key(b["name"]) in exchanged for b in bonds) / len(set(exchanged)), 3
        ),
        "bonds_in_exchange_list": len(set(exchanged)),
        "usd_m_in_scope": round(sum(r["usd_m"] for r in rows if r["scope"] != "out"), 1),
        "rows": rows,
    }


def npv(flows: dict[int, float], rate: float = 0.05, base: int = 2022) -> float:
    return sum(v / (1 + rate) ** (y - base) for y, v in flows.items())


def bilateral_flows(principal: float = 5.19, coupon: float = 0.028) -> dict[int, float]:
    """Debt Justice's reading of the bilateral deal: no payments 2023-2027, interest at
    2.8% from 2028, principal in equal parts 2039-2041."""
    flows, bal = {}, principal
    for y in range(2028, 2042):
        pay = principal / 3 if y >= 2039 else 0.0
        flows[y] = bal * coupon + pay
        bal -= pay
    return flows


def bond_flows(principal: float = 13.1, pdi: float = 1.17) -> dict[int, float]:
    """The April 2024 bondholder scenario as Debt Justice summarized it. Where the summary is
    silent, assumptions are explicit: equal annual amortization, a 5.75% coupon (midpoint of
    5% to 6.5%) on the haircut bonds, and past-due interest of 1.17bn (the total recognized in
    the October 2024 exchange, gh_apdr_2024 p22)."""
    flows: dict[int, float] = {2024: 0.13}

    def add(y, v):
        flows[y] = flows.get(y, 0.0) + v

    nb = 1.6  # no-haircut bond, 1.5%, repaid 2034-2043
    for y in range(2025, 2044):
        bal = nb * (1 - max(0, y - 2034) / 10)
        add(y, bal * 0.015 + (nb / 10 if y >= 2034 else 0))
    hb = (principal - nb) * (1 - 0.33)  # haircut bonds, repaid 2026-2038
    for y in range(2025, 2039):
        bal = hb * (1 - max(0, y - 2026) / 13)
        add(y, bal * 0.0575 + (hb / 13 if y >= 2026 else 0))
    p = pdi * (1 - 0.33)  # past-due interest, cut, repaid 2024-2030 without interest
    for y in range(2024, 2031):
        add(y, p / 7)
    return flows


def comparability() -> dict:
    bil, bnd = npv(bilateral_flows()), npv(bond_flows())
    published = {
        "bilateral_npv_bn": 3.23,
        "bond_npv_bn": 9.31,
        "bilateral_cents": 62,
        "bond_cents": 71,
    }
    out = {
        "discount_rate": 0.05,
        "base": "end-2022",
        "bilateral": {
            "nominal_bn": 5.19,
            "npv_bn": round(bil, 2),
            "cents_per_dollar": round(100 * bil / 5.19, 1),
            "published_npv_bn": 3.23,
            "error_pct": round(100 * (bil - 3.23) / 3.23, 1),
        },
        "bondholders": {
            "nominal_bn": 13.1,
            "npv_bn": round(bnd, 2),
            "cents_per_dollar": round(100 * bnd / 13.1, 1),
            "published_npv_bn": 9.31,
            "error_pct": round(100 * (bnd - 9.31) / 9.31, 1),
        },
        "published": published,
        "source": "gh_debtjustice_2024 pp1-3",
    }
    out["gap_cents"] = round(
        out["bondholders"]["cents_per_dollar"] - out["bilateral"]["cents_per_dollar"], 1
    )
    return out


def run() -> dict:
    res = {"scope": scope_eval(), "comparability": comparability()}
    (EVAL / "results").mkdir(exist_ok=True)
    (EVAL / "results" / "ghana.json").write_text(json.dumps(res, indent=1, default=float))
    return res


if __name__ == "__main__":
    r = run()
    s = r["scope"]
    print({k: v for k, v in s.items() if k != "rows"})
    for row in s["rows"]:
        if not row["correct"]:
            print("WRONG", row["name"], row["scope"], row["expected"])
    print(json.dumps(r["comparability"], indent=1))
