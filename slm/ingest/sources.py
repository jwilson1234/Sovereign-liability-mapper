"""Registry of every source document, with its publication date.

Publication dates come from the PDF creation date or the publisher's page. The as-of
filter in every query depends on these dates, so each one records where it came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class SourceDoc:
    doc_id: str
    source: str
    country: str
    title: str
    path: str  # relative to data/raw
    url: str
    published: date
    date_basis: str
    license: str = "publisher terms; not redistributed"


VP = "https://www.vie-publique.sn/documents/"
MOF_GH = "https://mofep.gov.gh/sites/default/files/reports/economic/"

DOCS: list[SourceDoc] = [
    SourceDoc(
        "sn_bulletin_2021q4",
        "sn_debt_bulletin",
        "SEN",
        "Bulletin statistique de la dette publique, T4 2021",
        "senegal/sn_bulletin_2021q4.pdf",
        VP,
        date(2022, 4, 29),
        "PDF creation date",
    ),
    SourceDoc(
        "sn_bulletin_2022q1",
        "sn_debt_bulletin",
        "SEN",
        "Bulletin statistique de la dette publique, T1 2022",
        "senegal/sn_bulletin_2022q1.pdf",
        VP + "8443",
        date(2022, 4, 29),
        "PDF creation date",
    ),
    SourceDoc(
        "sn_bulletin_2023q2",
        "sn_debt_bulletin",
        "SEN",
        "Bulletin statistique de la dette publique, T2 2023",
        "senegal/sn_bulletin_2023q2.pdf",
        VP + "8451",
        date(2023, 12, 7),
        "PDF modification date",
    ),
    SourceDoc(
        "sn_bulletin_2024q1",
        "sn_debt_bulletin",
        "SEN",
        "Bulletin statistique de la dette publique, T1 2024",
        "senegal/sn_bulletin_2024q1.pdf",
        VP + "8434",
        date(2024, 9, 25),
        "PDF creation date (one day before the backtest cutoff)",
    ),
    SourceDoc(
        "sn_bulletin_2024q2",
        "sn_debt_bulletin",
        "SEN",
        "Bulletin statistique de la dette publique, T2 2024",
        "senegal/sn_bulletin_2024q2.pdf",
        VP + "8433",
        date(2024, 9, 25),
        "PDF creation date (one day before the backtest cutoff)",
    ),
    SourceDoc(
        "sn_bulletin_revised",
        "sn_debt_bulletin_revised",
        "SEN",
        "Bulletin statistique de la dette publique 2019-2024 (revised, post-audit)",
        "senegal/sn_bulletin_revised_2019_2024.pdf",
        VP + "13938",
        date(2026, 7, 14),
        "Publication date printed on cover",
    ),
    SourceDoc(
        "gh_apdr_2023",
        "gh_public_debt_report",
        "GHA",
        "Ghana Annual Public Debt Report 2023",
        "ghana/gh_apdr_2023.pdf",
        MOF_GH + "2023-Annual-Public-Debt-Report.pdf",
        date(2024, 9, 20),
        "PDF creation date",
    ),
    SourceDoc(
        "gh_apdr_2024",
        "gh_public_debt_report",
        "GHA",
        "Ghana Annual Public Debt Report 2024",
        "ghana/gh_apdr_2024.pdf",
        MOF_GH + "2024-Annual-Public-Debt-Report.pdf",
        date(2025, 6, 5),
        "PDF creation date",
    ),
    SourceDoc(
        "gh_debtjustice_2024",
        "debt_justice",
        "GHA",
        "Analysis of Ghana's debt restructuring negotiations (ISODEC and Debt Justice)",
        "ghana/gh_debtjustice_2024.pdf",
        "https://debtjustice.org.uk/wp-content/uploads/2024/05/"
        "Ghana-restructuring-analysis_05.24.pdf",
        date(2024, 5, 10),
        "PDF creation date",
    ),
]

BY_ID = {d.doc_id: d for d in DOCS}
