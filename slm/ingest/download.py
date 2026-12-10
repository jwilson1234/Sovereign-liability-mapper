"""Download every registered source document into data/raw (not committed to git)."""

from __future__ import annotations

import re

import requests

from slm.config import RAW
from slm.ingest.sources import DOCS

SLUGS = {
    "sn_bulletin_2022q1": "8443/bulletin-statistique-de-la-dette-publique-du-senegal-1er-"
    "trimestre-2022-ministere-des-finances-et-du-budget",
    "sn_bulletin_2023q2": "8451/bulletin-statistique-de-la-dette-publique-du-senegal-au-2e-"
    "trimestre-2023-ministere-des-finances-et-du-budget",
    "sn_bulletin_2024q1": "8434/bulletin-statistique-de-la-dette-publique-du-senegal-au-1er-"
    "trimestre-2024-ministere-des-finances-et-du-budget",
    "sn_bulletin_2024q2": "8433/bulletin-statistique-de-la-dette-publique-du-senegal-2e-"
    "trimestre-2024-ministere-des-finances-et-du-budget",
    "sn_bulletin_revised": "13938/bulletin-statistique-dette-publique-2019-2024-senegal",
}
DIRECT = {
    "sn_bulletin_2021q4": "https://www.vie-publique.sn/docs/c3cd1efd-799a-4ff7-8aed-"
    "b61a8faeab8e/bulletin-statistique-de-la-dette-publique-du-senegal-"
    "au-4e-trimestre-2021-direction-de-la-dette-publique-du-ministere.pdf",
}


def pdf_url(doc_id: str, url: str) -> str:
    if doc_id in DIRECT:
        return DIRECT[doc_id]
    if doc_id in SLUGS:
        page = requests.get(
            "https://www.vie-publique.sn/documents/" + SLUGS[doc_id], timeout=60
        ).text
        return "https://www.vie-publique.sn" + re.findall(r"/docs/[^\"'\s<>]+\.pdf", page)[0]
    return url


def download_all() -> None:
    for d in DOCS:
        out = RAW / d.path
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(pdf_url(d.doc_id, d.url), timeout=180)
        r.raise_for_status()
        out.write_bytes(r.content)
        print("downloaded", d.doc_id)


if __name__ == "__main__":
    download_all()
