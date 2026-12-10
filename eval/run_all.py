"""Run every evaluation and write eval/results/results.json and results.md.

Usage: python -m eval.run_all   (after ingestion and extraction)
"""

from __future__ import annotations

import json
import time

from slm.analytics import senegal_backtest
from slm.config import EVAL
from slm.extract.llm import spent_usd
from slm.restructure import engine

from . import extraction, matching


def run() -> dict:
    t0 = time.time()
    m = matching.run()
    x = extraction.run()
    s = senegal_backtest.run()
    g = engine.run()
    res = {
        "extraction_cell_accuracy": x["accuracy"],
        "extraction_labeled_cells": x["labeled_cells"],
        "matching": {k: v for k, v in m.items() if k != "unlabeled_names"},
        "senegal": {
            k: s[k]
            for k in (
                "total_actual_revision_bn_fcfa",
                "total_actual_revision_usd_bn",
                "share_of_revision_in_flagged_groups",
                "spearman_gap_vs_revision",
                "total_gap_lower_bound_bn_fcfa",
            )
        },
        "ghana_scope_accuracy": g["scope"]["accuracy"],
        "ghana_bond_recall": g["scope"]["bond_recall"],
        "ghana_bilateral_npv_error_pct": g["comparability"]["bilateral"]["error_pct"],
        "ghana_bond_npv_error_pct": g["comparability"]["bondholders"]["error_pct"],
        "llm_spend_usd_total": round(spent_usd(), 3),
        "eval_seconds": round(time.time() - t0, 1),
    }
    (EVAL / "results" / "results.json").write_text(json.dumps(res, indent=1, default=float))
    mm = res["matching"]
    md = [
        "| Check | Result |",
        "|---|---|",
        f"| Extraction, cell accuracy ({x['labeled_cells']} hand-labeled cells, 6 pages) "
        f"| {x['accuracy']:.1%} |",
        f"| Creditor matching F1: LLM normalization + Splink | "
        f"{mm['llm_normalize_plus_splink']['f1']} (precision "
        f"{mm['llm_normalize_plus_splink']['precision']}) |",
        f"| Creditor matching F1: LLM-only baseline | {mm['llm_only_baseline']['f1']} "
        f"(precision {mm['llm_only_baseline']['precision']}) |",
        f"| Creditor matching F1: exact-match baseline | {mm['exact_match_baseline']['f1']} |",
        f"| Senegal: revision in creditor groups the tool flagged | "
        f"{s['share_of_revision_in_flagged_groups']:.1%} |",
        f"| Senegal: rank correlation, gap vs revision (4 groups) | "
        f"{s['spearman_gap_vs_revision']} |",
        f"| Ghana: restructuring scope accuracy ({len(g['scope']['rows'])} items) | "
        f"{g['scope']['accuracy']:.0%} |",
        f"| Ghana: bilateral NPV vs Debt Justice (3.23bn) | "
        f"{g['comparability']['bilateral']['npv_bn']}bn, "
        f"{g['comparability']['bilateral']['error_pct']}% |",
        f"| Ghana: bondholder NPV vs Debt Justice (9.31bn) | "
        f"{g['comparability']['bondholders']['npv_bn']}bn, "
        f"{g['comparability']['bondholders']['error_pct']}% |",
        f"| Total LLM spend | ${res['llm_spend_usd_total']} |",
    ]
    (EVAL / "results" / "results.md").write_text("\n".join(md) + "\n")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
