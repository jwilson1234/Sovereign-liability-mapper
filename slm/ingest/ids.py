"""World Bank International Debt Statistics (source 6), by creditor.

Two loaders:
- the live API, which serves only the latest edition;
- archived editions (Excel files), needed to see what was reported before a revision.
"""

from __future__ import annotations

import json
from datetime import date

import requests

from slm import db
from slm.config import CACHE

API = "https://api.worldbank.org/v2/sources/6/country/{c}/series/{s}/counterpart-area/all/time/all"
SERIES = {
    "DT.DOD.DPPG.CD": "stock",
    "DT.COM.DPPG.CD": "commitments",
    "DT.DIS.DPPG.CD": "disbursements",
    "DT.AMT.DPPG.CD": "principal_repaid",
    "DT.INT.DPPG.CD": "interest_paid",
    "DT.NFL.DPPG.CD": "net_flows",
}
# Case countries, screen validation countries, and peers used to calibrate disbursement profiles.
COUNTRIES = [
    "SEN",
    "GHA",
    "ZMB",
    "MOZ",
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
    "NGA",
    "GIN",
    "MRT",
    "MDG",
    "COD",
    "AGO",
    "CPV",
    "GAB",
]


def _fetch(country: str, series: str) -> dict:
    path = CACHE / "ids_api" / f"{country}_{series}.json"
    if path.exists():
        return json.loads(path.read_text())
    path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(
        API.format(c=country, s=series), params={"format": "json", "per_page": 20000}, timeout=120
    )
    r.raise_for_status()
    path.write_text(r.text)
    return r.json()


def load_api(countries: list[str] = COUNTRIES) -> int:
    n = 0
    for c in countries:
        for s in SERIES:
            d = _fetch(c, s)
            updated = date.fromisoformat(d["lastupdated"])
            vintage = f"api-{d['lastupdated']}"
            rows = []
            for r in d["source"]["data"]:
                if r["value"] is None:
                    continue
                v = {x["concept"]: x for x in r["variable"]}
                cp = v["Counterpart-Area"]
                year = int(v["Time"]["id"][2:])
                rows.append(
                    (
                        c,
                        cp["id"],
                        cp["value"].strip(),
                        SERIES[s],
                        year,
                        r["value"],
                        vintage,
                        updated,
                    )
                )
            n += db.insert_rows(
                "ids_series",
                [
                    "country",
                    "creditor_code",
                    "creditor",
                    "series",
                    "year",
                    "value",
                    "vintage",
                    "published",
                ],
                rows,
            )
    return n


if __name__ == "__main__":
    print("ids rows:", load_api())
