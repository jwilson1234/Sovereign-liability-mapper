"""Fail if any tracked metric in eval/results/results.json fell below eval/baseline.json."""

from __future__ import annotations

import json
import sys

from slm.config import EVAL

HIGHER_IS_BETTER = [
    ("extraction_cell_accuracy",),
    ("matching", "llm_normalize_plus_splink", "f1"),
    ("senegal", "share_of_revision_in_flagged_groups"),
    ("ghana_scope_accuracy",),
    ("ghana_bond_recall",),
]


def get(d: dict, path: tuple):
    for k in path:
        d = d[k]
    return d


def main() -> int:
    cur = json.loads((EVAL / "results" / "results.json").read_text())
    base = json.loads((EVAL / "baseline.json").read_text())
    failed = [p for p in HIGHER_IS_BETTER if get(cur, p) < get(base, p) - 1e-9]
    for p in failed:
        print("REGRESSION", ".".join(p), get(base, p), "->", get(cur, p))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
