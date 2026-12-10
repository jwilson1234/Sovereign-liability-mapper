"""LLM extraction of debt-table rows into a fixed schema, with number grounding.

Only pages that hold debt tables are sent to the model (see PAGES). Every extracted amount
must appear in the page text, or the record is rejected and logged.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, field_validator

from slm import db
from slm.config import RUNS
from slm.extract.llm import call_tool
from slm.ingest.sources import BY_ID

# (doc_id, page) pairs selected by keyword filter and table titles; see DECISIONS.md.
# Wide tables exceed one response, so FOCUS limits them to the columns the analysis uses.
FOCUS: dict[tuple[str, int], str] = {
    ("sn_bulletin_2022q1", 2): "Only the T4 2021 and T1 2022 columns of table A.2.",
    ("sn_bulletin_revised", 7): "Only the 2021, 2022 and 2023 columns.",
    ("gh_apdr_2024", 22): "Only the Principal Amount column of Table 3.1, metric "
    "exchange_principal, period_end 2024-10-09.",
}
PAGES: list[tuple[str, int]] = [
    ("sn_bulletin_2021q4", 5),
    ("sn_bulletin_2022q1", 2),
    ("sn_bulletin_2022q1", 5),
    ("sn_bulletin_2023q2", 15),
    ("sn_bulletin_2023q2", 18),
    ("sn_bulletin_2023q2", 26),
    ("sn_bulletin_2024q1", 15),
    ("sn_bulletin_2024q1", 18),
    ("sn_bulletin_2024q2", 15),
    ("sn_bulletin_2024q2", 18),
    ("sn_bulletin_2024q2", 26),
    ("sn_bulletin_revised", 7),
    ("sn_bulletin_revised", 10),
    ("gh_apdr_2023", 34),
    ("gh_apdr_2023", 36),
    ("gh_apdr_2024", 22),
]

CREDITOR_TYPES = [
    "multilateral",
    "bilateral_paris_club",
    "bilateral_non_paris_club",
    "bilateral",
    "export_credit",
    "commercial_bank",
    "bondholders",
    "commercial_other",
    "imf",
    "domestic",
    "total",
    "other",
]
METRICS = ["stock", "new_commitment", "exchange_principal", "past_due_interest"]


class Row(BaseModel):
    creditor_raw: str
    creditor_type: str
    is_subtotal: bool
    instrument: str | None = None
    metric: str
    period_end: str  # YYYY-MM-DD
    amount: float
    amount_text: str  # the number exactly as printed
    unit: str  # e.g. "billion FCFA", "million USD", "USD"
    currency_of_debt: str | None = None
    coupon_pct: float | None = None
    issue_date: str | None = None
    maturity_date: str | None = None

    @field_validator("creditor_type")
    @classmethod
    def _ct(cls, v):
        return v if v in CREDITOR_TYPES else "other"


TOOL = {
    "name": "record_rows",
    "description": "Record every data row of the debt tables on this page.",
    "input_schema": {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "creditor_raw": {
                            "type": "string",
                            "description": "Row label exactly as printed",
                        },
                        "creditor_type": {"type": "string", "enum": CREDITOR_TYPES},
                        "is_subtotal": {
                            "type": "boolean",
                            "description": "True for totals and group subtotals",
                        },
                        "instrument": {"type": ["string", "null"]},
                        "metric": {"type": "string", "enum": METRICS},
                        "period_end": {"type": "string", "description": "YYYY-MM-DD of the column"},
                        "amount": {"type": "number"},
                        "amount_text": {
                            "type": "string",
                            "description": "The amount exactly as printed on the page",
                        },
                        "unit": {"type": "string"},
                        "currency_of_debt": {"type": ["string", "null"]},
                        "coupon_pct": {"type": ["number", "null"]},
                        "issue_date": {"type": ["string", "null"]},
                        "maturity_date": {"type": ["string", "null"]},
                    },
                    "required": [
                        "creditor_raw",
                        "creditor_type",
                        "is_subtotal",
                        "metric",
                        "period_end",
                        "amount",
                        "amount_text",
                        "unit",
                    ],
                },
            }
        },
        "required": ["rows"],
    },
}

SYSTEM = (
    "You extract sovereign debt tables into structured rows. Pages may be in French. "
    "Record one row per table cell that holds an amount of debt (stock outstanding, new "
    "commitments, or bond exchange principal), for every column that is a period. "
    "Skip percentages, ratios, yields, prices, maturities and interest-rate rows. "
    "amount_text must be copied character for character from the page. Do not compute, "
    "convert or infer any number. In French tables a space separates thousands and a comma "
    "is the decimal mark. Columns such as 'T4 2021' end on 2021-12-31; a bare year ends on "
    "December 31; 'T1 2024' ends 2024-03-31; 'juin 2023' or 'T2 2023' ends 2023-06-30."
)


def iso_date(s: str | None) -> str | None:
    """YYYY-MM-DD or DD/MM/YYYY to ISO; anything vaguer (a bare year) returns None."""
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def norm_num(s: str) -> str:
    return re.sub(r"[\s  ,.']", "", s)


def grounded(row: Row, text: str) -> bool:
    if norm_num(row.amount_text) not in norm_num(text):
        return False
    digits = norm_num(row.amount_text).lstrip("0")
    return bool(digits) and digits.isdigit()


def extract_page(doc_id: str, page_no: int) -> tuple[list[Row], list[dict]]:
    text = db.query_df(
        "select text from pages where doc_id=%s and page_no=%s", (doc_id, page_no)
    ).text[0]
    doc = BY_ID[doc_id]
    user = (
        f"Document: {doc.title} (country {doc.country}).\nPage {page_no} text:\n"
        f"<page>\n{text}\n</page>"
    )
    if (doc_id, page_no) in FOCUS:
        user += "\n" + FOCUS[(doc_id, page_no)]
    out = call_tool(f"extract:{doc_id}:{page_no}", SYSTEM, user, TOOL)
    kept, rejected = [], []
    for raw in out.get("rows", []):
        try:
            r = Row(**raw)
        except Exception as e:  # schema failure
            rejected.append({"doc_id": doc_id, "page": page_no, "row": raw, "why": str(e)[:120]})
            continue
        if grounded(r, text):
            kept.append(r)
        else:
            rejected.append({"doc_id": doc_id, "page": page_no, "row": raw, "why": "ungrounded"})
    return kept, rejected


def run() -> dict:
    all_rejected, n = [], 0
    with db.connect() as conn:
        conn.execute("delete from liabilities where source like 'extract:%'")
    for doc_id, page in PAGES:
        rows, rej = extract_page(doc_id, page)
        all_rejected += rej
        doc = BY_ID[doc_id]
        recs = []
        for i, r in enumerate(rows):
            amount = r.amount
            recs.append(
                (
                    f"{doc_id}:{page}:{i}",
                    f"extract:{r.metric}",
                    doc_id,
                    page,
                    doc.country,
                    doc.published,
                    r.creditor_raw,
                    r.creditor_type,
                    r.instrument,
                    r.currency_of_debt,
                    amount if r.metric == "new_commitment" else None,
                    amount if r.metric != "new_commitment" else None,
                    iso_date(r.period_end),
                    iso_date(r.maturity_date),
                    None if r.coupon_pct is None else str(r.coupon_pct),
                    json.dumps(
                        {
                            "subtotal": r.is_subtotal,
                            "unit": r.unit,
                            "metric": r.metric,
                            "amount_text": r.amount_text,
                            "issue_date": r.issue_date,
                            "maturity_raw": r.maturity_date,
                        }
                    ),
                )
            )
        n += db.insert_rows(
            "liabilities",
            [
                "liability_id",
                "source",
                "doc_id",
                "page_no",
                "country",
                "published",
                "creditor_raw",
                "creditor_type",
                "instrument",
                "currency",
                "committed",
                "outstanding",
                "as_of",
                "maturity_date",
                "interest_rate",
                "quote",
            ],
            recs,
        )
    RUNS.mkdir(exist_ok=True)
    (RUNS / "extraction_rejects.json").write_text(json.dumps(all_rejected, indent=1))
    return {"kept": n, "rejected": len(all_rejected)}


if __name__ == "__main__":
    print(run())
