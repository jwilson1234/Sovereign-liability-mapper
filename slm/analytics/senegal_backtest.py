"""Senegal hidden-debt backtest at the creditor-group level.

Inputs: only documents published before the cutoff (as-of filter on liabilities.published).
Model: implied end-2023 stock = reported end-2022 stock + expected 2023 disbursements on known
commitments - expected 2023 amortization, using peer profiles. Gap = implied - reported.
Both ends come from the same bulletin layout (multilateral excludes the IMF and BOAD).
Known commitments are a lower bound (bulletins for 2022 Q2 to Q4 and 2023 H2 were not
published), so gaps are lower bounds too.
Ground truth: the same creditor groups at end-2023 in the revised 2026 bulletin.
"""

from __future__ import annotations

import json
from datetime import date

import pandas as pd

from slm import db
from slm.analytics.profiles import all_profiles
from slm.config import EVAL, SENEGAL_CUTOFF

GROUPS = ["multilateral", "bilateral", "export_credit", "commercial"]
PROFILE_OF = {
    "multilateral": "multilateral",
    "bilateral": "bilateral",
    "export_credit": "private",
    "commercial": "private",
}
# Row labels per group, as printed. Pre-audit end-2023 groups follow the 2024 bulletin layout,
# where the IMF sits under residents (BCEAO (FMI)) and BOAD has its own line.
PRE = {
    "multilateral": ["Multilatérale"],
    "bilateral": ["Bilatérale"],
    "export_credit": ["Crédit à l'exportation"],
    "commercial": ["Eurobonds", "Banques", "Autre commerciale"],
}
POST_2023 = {
    "multilateral": (["Multilatéraux"], ["FMI", "BOAD"]),
    "bilateral": (["Bilatéraux"], []),
    "export_credit": (["Crédits à l'exportation"], []),
    "commercial": (["Commerciaux"], []),
}
COMMIT_LABELS = {
    "multilateral": ["MULTILATERAUX", "Multilatéraux"],
    "bilateral": ["BILATERAUX", "Bilatéraux"],
    "export_credit": ["EXPORTATION", "Crédit à l'exportation"],
    "commercial": ["COMMERCIAUX", "Commerciaux"],
}
FCFA_PER_USD_2023 = 593  # rate printed in the revised bulletin, Tableau 9


def rows(as_of: date, doc_like: str = "sn_bulletin_%%") -> pd.DataFrame:
    return db.query_df(
        "select liability_id, doc_id, page_no, creditor_raw, as_of, outstanding, committed, "
        "published, quote "
        "from liabilities where country='SEN' and doc_id like %s and published < %s",
        (doc_like, as_of),
    )


def apos(s: str) -> str:
    return s.replace("\u2019", "'")


def stock(
    df: pd.DataFrame, doc: str, labels: list[str], period: str, nonresident_only: bool = True
) -> tuple[float, list]:
    """Sum the rows with these labels; in the residence table keep the non-resident block."""
    d = df[
        (df.doc_id == doc) & (df.as_of == date.fromisoformat(period)) & df.outstanding.notna()
    ].copy()
    d["order"] = d.liability_id.str.rsplit(":", n=1).str[-1].astype(int)
    d = d.sort_values("order")
    if nonresident_only:
        start = d[d.creditor_raw.str.contains("non-résidents")].order.min()
        d = d[d.order > start]
    sel = d[d.creditor_raw.map(apos).isin(labels)].drop_duplicates("creditor_raw")
    return float(sel.outstanding.sum()), sel[["doc_id", "page_no", "creditor_raw"]].values.tolist()


def annual_commitments(df: pd.DataFrame) -> dict[str, dict[int, float]]:
    """Known commitments per group and year, reconciling quarter vs year-to-date columns.

    A December column can appear twice (Q4 and full-year cumulative). The full-year value is
    the one equal to the sum of the other quarters plus Q4; the check is arithmetic.
    """
    c = df[df.committed.notna()].copy()
    out: dict[str, dict[int, float]] = {g: {} for g in GROUPS}
    for g in GROUPS:
        sub = c[c.creditor_raw.isin(COMMIT_LABELS[g])]
        for doc, d in sub.groupby("doc_id"):
            by_period = d.groupby("as_of").committed.apply(lambda s: sorted(set(s))).to_dict()
            for period, vals in by_period.items():
                y = period.year
                quarters = sum(
                    by_period.get(date(y, m, {3: 31, 6: 30, 9: 30}[m]), [0])[0] for m in (3, 6, 9)
                )
                if period.month == 12 and len(vals) == 2:
                    full = vals[1] if abs(quarters + vals[0] - vals[1]) < 0.5 else max(vals)
                    out[g][y] = max(out[g].get(y, 0.0), full)
                elif period.month == 12 and len(vals) == 1:
                    # One December value: it is the full year when the quarters add up to it
                    # (Q4 was zero), or when it is the "Cumul 2020" column with no quarters.
                    if abs(quarters - vals[0]) < 0.5 or (quarters == 0 and y == 2020):
                        out[g][y] = max(out[g].get(y, 0.0), vals[0])
                elif period.month in (3, 6) and doc[-6:] in (f"{y}q1", f"{y}q2"):
                    out[g][y] = max(out[g].get(y, 0.0), vals[-1])  # year-to-date tables
    return out


def run(cutoff: date = SENEGAL_CUTOFF) -> dict:
    pre = rows(cutoff)
    assert (pre.published < cutoff).all()
    prof = all_profiles()
    commits = annual_commitments(pre)
    table = []
    for g in GROUPS:
        p = prof[PROFILE_OF[g]]
        s22, ev22 = stock(pre, "sn_bulletin_2023q2", PRE[g], "2022-12-31")
        s23, ev23 = stock(pre, "sn_bulletin_2024q1", PRE[g], "2023-12-31")
        disb = 0.0
        for y, amt in commits[g].items():
            k = 2023 - y
            if 0 <= k < len(p["disbursement_profile"]):
                disb += amt * p["disbursement_profile"][k]
        amort = s22 * p["amortization_rate"]
        implied = s22 + disb - amort
        table.append(
            {
                "group": g,
                "reported_2022": s22,
                "reported_2023_pre_audit": s23,
                "known_commitments": commits[g],
                "expected_disbursements": round(disb, 1),
                "expected_amortization": round(amort, 1),
                "implied_2023": round(implied, 1),
                "gap_lower_bound": round(implied - s23, 1),
                "evidence": ev22 + ev23,
            }
        )
    post = db.query_df(
        "select doc_id, page_no, creditor_raw, as_of, outstanding from liabilities "
        "where doc_id='sn_bulletin_revised' and page_no=7 and as_of='2023-12-31'"
    )
    post["label"] = post.creditor_raw.map(apos)
    post = post.drop_duplicates("label")
    for t in table:
        plus, minus = POST_2023[t["group"]]
        t["revised_2023"] = float(
            post[post.label.isin(plus)].outstanding.sum()
            - post[post.label.isin(minus)].outstanding.sum()
        )
        t["actual_revision"] = round(t["revised_2023"] - t["reported_2023_pre_audit"], 1)
        t["flagged"] = t["gap_lower_bound"] > 0.10 * t["reported_2023_pre_audit"]
    df = pd.DataFrame(table)
    total_rev = df.actual_revision.sum()
    pos = df[df.actual_revision > 0].actual_revision.sum()
    caught = df[df.flagged & (df.actual_revision > 0)].actual_revision.sum()
    rank = df[["gap_lower_bound", "actual_revision"]].rank()
    spearman = float(rank.gap_lower_bound.corr(rank.actual_revision))
    # Baseline: one country-level gap, with no localization to creditor groups.
    country_gap = df.gap_lower_bound.sum()
    result = {
        "cutoff": cutoff.isoformat(),
        "documents_used": sorted(pre.doc_id.unique().tolist()),
        "unit": "billion FCFA",
        "groups": table,
        "total_actual_revision_bn_fcfa": round(total_rev, 1),
        "total_actual_revision_usd_bn": round(total_rev / FCFA_PER_USD_2023, 2),
        "total_gap_lower_bound_bn_fcfa": round(country_gap, 1),
        "share_of_revision_in_flagged_groups": round(caught / pos, 3) if pos else None,
        "spearman_gap_vs_revision": round(spearman, 3),
        "baseline_country_level": {
            "gap_bn_fcfa": round(country_gap, 1),
            "note": "Signals that debt is missing, but not where: localization score undefined.",
        },
    }
    (EVAL / "results").mkdir(exist_ok=True)
    (EVAL / "results" / "senegal_backtest.json").write_text(
        json.dumps(result, indent=1, default=str)
    )
    return result


if __name__ == "__main__":
    r = run()
    for g in r["groups"]:
        print(
            g["group"],
            g["reported_2022"],
            g["reported_2023_pre_audit"],
            g["implied_2023"],
            g["gap_lower_bound"],
            g["revised_2023"],
            g["actual_revision"],
            g["flagged"],
            g["known_commitments"],
        )
    print({k: v for k, v in r.items() if k not in ("groups",)})
