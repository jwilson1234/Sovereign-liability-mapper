"""Tier 1 reporting-risk screen from World Bank IDS totals, for any reporting country.

Signals per country-year (all computed from one IDS edition):
- commit_gap: disbursements implied by the last six years of commitments (peer profile)
  minus reported disbursements, over the stock.
- stock_flow: change in stock minus reported net flows, over the prior stock.
- interest_jump: interest paid over the prior stock, minus the country's own 5-year median.
Each signal is turned into a z-score against all countries in the same year, and the score
is their mean. A high score means the reported figures are internally inconsistent; it is a
prompt for an analyst, not a finding.

Validation needs the IDS edition published before each revelation (archive files on
thedocs.worldbank.org). Run on the live API edition, the screen sees revised data.
"""

from __future__ import annotations

import pandas as pd

from slm import db
from slm.analytics.profiles import all_profiles


def panel(vintage_like: str = "api-%%") -> pd.DataFrame:
    df = db.query_df(
        "select country, year, series, value from ids_series where creditor='World' "
        "and vintage like %s",
        (vintage_like,),
    )
    return df.pivot_table(index=["country", "year"], columns="series", values="value").reset_index()


def signals(df: pd.DataFrame) -> pd.DataFrame:
    prof = all_profiles()
    # Commitment-weighted average of the three type profiles, as a total-debt profile.
    p = [sum(prof[t]["disbursement_profile"][k] for t in prof) / 3 for k in range(6)]
    out = []
    for c, g in df.groupby("country"):
        g = g.set_index("year").sort_index()
        for t in g.index:
            if t - 6 not in g.index:
                continue
            implied = sum(
                g.commitments.get(t - j - k, 0) * p[k]
                for j in range(3)
                for k in range(6)
                if t - j - k in g.index
            )
            actual = sum(g.disbursements.get(t - j, 0) for j in range(3))
            prev = g.stock.get(t - 1)
            if not prev or pd.isna(g.stock.get(t)) or pd.isna(g.disbursements.get(t)):
                continue  # skips projection years, which have no reported stock
            rate = g.interest_paid / g.stock.shift(1)
            med = rate.loc[t - 5 : t - 1].median()
            out.append(
                {
                    "country": c,
                    "year": t,
                    "commit_gap": (implied - actual) / g.stock[t],
                    "stock_flow": (g.stock[t] - prev - g.net_flows.get(t, 0)) / prev,
                    "interest_jump": rate.get(t, float("nan")) - med,
                }
            )
    s = pd.DataFrame(out)
    for col in ["commit_gap", "stock_flow", "interest_jump"]:
        s[col + "_z"] = s.groupby("year")[col].transform(lambda x: (x - x.mean()) / x.std())
    s["score"] = s[[c for c in s.columns if c.endswith("_z")]].mean(axis=1)
    return s


def latest(n: int = 10) -> pd.DataFrame:
    s = signals(panel()).dropna(subset=["score"])
    y = s.year.max()
    return s[s.year == y].sort_values("score", ascending=False).head(n)


if __name__ == "__main__":
    print(latest().round(3).to_string(index=False))
