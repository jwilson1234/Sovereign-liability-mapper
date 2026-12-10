"""Cell-level extraction accuracy against hand-labeled cells (eval/labels/extraction_cells.csv).

A labeled cell counts as correct when an extracted record on the same page has the same row
label (after cleaning; a label may be followed by extra printed columns such as the coupon),
the same period (when the label gives one) and the same amount.
"""

from __future__ import annotations

import json

import pandas as pd

from slm import db
from slm.config import EVAL
from slm.resolve.creditors import clean


def run() -> dict:
    lab = pd.read_csv(EVAL / "labels" / "extraction_cells.csv")
    ext = db.query_df(
        "select doc_id, page_no, creditor_raw, as_of, "
        "coalesce(outstanding, committed) amount from liabilities"
    )
    ext["key"] = ext.creditor_raw.map(lambda s: clean(s.replace("(2)", "")))
    misses = []
    for r in lab.itertuples():
        want = clean(r.row_label)
        same_row = ext.key.map(lambda k, w=want: k == w or k.startswith(w + " "))
        cand = ext[(ext.doc_id == r.doc_id) & (ext.page_no == r.page) & same_row]
        if isinstance(r.period_end, str):
            cand = cand[cand.as_of.astype(str) == r.period_end]
        hit = (abs(cand.amount - r.amount) < 0.01).any()
        if not hit:
            misses.append(
                {
                    "doc": r.doc_id,
                    "page": r.page,
                    "row": r.row_label,
                    "period": r.period_end,
                    "label": r.amount,
                    "extracted": cand.amount.tolist(),
                }
            )
    res = {
        "labeled_cells": len(lab),
        "correct": len(lab) - len(misses),
        "accuracy": round(1 - len(misses) / len(lab), 3),
        "pages": int(lab.groupby(["doc_id", "page"]).ngroups),
        "misses": misses,
    }
    (EVAL / "results" / "extraction.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print({k: v for k, v in r.items() if k != "misses"})
    for m in r["misses"]:
        print(m)
