"""Peer-calibrated disbursement and amortization profiles by creditor type.

For each creditor type, disbursements in year t are modeled as a distributed lag of
commitments: disb_t = sum_k p(k) * commit_{t-k}, k = 0..5, fitted by non-negative least
squares pooled across peer countries. Amortization is principal repaid over the prior
year's stock. Senegal is excluded, and only years up to 2019 are used, so the profiles
cannot carry information from Senegal's revision.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import requests
from scipy.optimize import nnls

from slm.config import CACHE

PEERS = [
    "CIV",
    "BEN",
    "MLI",
    "BFA",
    "NER",
    "TGO",
    "CMR",
    "KEN",
    "TZA",
    "UGA",
    "RWA",
    "ETH",
    "GIN",
    "MRT",
    "MDG",
    "CPV",
]
TYPES = {"multilateral": "MLAT", "bilateral": "BLAT", "private": "PRVT"}
LAGS = 6
LAST_YEAR = 2019
URL = "https://api.worldbank.org/v2/sources/6/country/{c}/series/{s}/counterpart-area/WLD/time/all"


def _series(series: str) -> pd.DataFrame:
    path = CACHE / "ids_type" / f"{series}.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(
            URL.format(c=";".join(PEERS), s=series),
            params={"format": "json", "per_page": 20000},
            timeout=120,
        )
        r.raise_for_status()
        path.write_text(r.text)
    d = json.loads(path.read_text())
    rows = []
    for r in d["source"]["data"]:
        v = {x["concept"]: x for x in r["variable"]}
        rows.append((v["Country"]["id"], int(v["Time"]["id"][2:]), r["value"]))
    return pd.DataFrame(rows, columns=["country", "year", series])


def _panel(code: str) -> pd.DataFrame:
    names = {
        f"DT.COM.{code}.CD": "commit",
        f"DT.DIS.{code}.CD": "disb",
        f"DT.AMT.{code}.CD": "amort",
        f"DT.DOD.{code}.CD": "stock",
    }
    df = None
    for s, n in names.items():
        x = _series(s).rename(columns={s: n})
        df = x if df is None else df.merge(x, on=["country", "year"], how="outer")
    return df.sort_values(["country", "year"])


def fit(ctype: str) -> dict:
    df = _panel(TYPES[ctype]).fillna(0.0)
    X, y = [], []
    for _, g in df.groupby("country"):
        g = g.set_index("year")
        for t in range(1990 + LAGS, LAST_YEAR + 1):
            if t not in g.index:
                continue
            X.append([g.commit.get(t - k, 0.0) for k in range(LAGS)])
            y.append(g.disb[t])
    p, _ = nnls(np.array(X) / 1e9, np.array(y) / 1e9)
    df["prev_stock"] = df.groupby("country").stock.shift(1)
    a = df[(df.year <= LAST_YEAR) & (df.prev_stock > 0)]
    amort_rate = float(a.amort.sum() / a.prev_stock.sum())
    return {
        "type": ctype,
        "disbursement_profile": [round(float(v), 4) for v in p],
        "amortization_rate": round(amort_rate, 4),
        "n_obs": len(y),
        "peers": PEERS,
        "years": f"{1990 + LAGS}-{LAST_YEAR}",
    }


def all_profiles() -> dict[str, dict]:
    return {t: fit(t) for t in TYPES}


if __name__ == "__main__":
    print(json.dumps(all_profiles(), indent=1))
