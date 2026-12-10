"""Pairwise precision, recall and F1 for creditor entity resolution.

Ground truth: eval/labels/creditor_entities.csv, a hand-assigned entity for every creditor
name in the Senegal sources. Every pair of names is scored, so recall is not sampled.
"""

from __future__ import annotations

import itertools
import json

import pandas as pd

from slm.config import EVAL
from slm.extract.llm import call_tool
from slm.resolve.creditors import clean, clusters, creditor_names, normalize, splink_pairs


def pair_scores(names: list[str], pred: list, truth: dict[str, str]) -> dict:
    tp = fp = fn = 0
    idx = [i for i, n in enumerate(names) if n in truth]
    for i, j in itertools.combinations(idx, 2):
        t = truth[names[i]] == truth[names[j]]
        p = pred[i] == pred[j]
        tp += t and p
        fp += p and not t
        fn += t and not p
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "f1": round(f1, 3),
        "true_pairs": tp + fn,
        "labeled_names": len(idx),
    }


LLM_ONLY_TOOL = {
    "name": "cluster_creditors",
    "description": "Assign the same group id to names that refer to the same creditor.",
    "input_schema": {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"id": {"type": "integer"}, "group": {"type": "string"}},
                    "required": ["id", "group"],
                },
            }
        },
        "required": ["items"],
    },
}


def llm_only(df: pd.DataFrame) -> list:
    listing = "\n".join(f"{r.unique_id}\t{r.name}" for r in df.itertuples())
    out = call_tool(
        "eval:llm_only_match",
        "You deduplicate creditor names from sovereign debt statistics in French and English. "
        "Give two names the same group only if they refer to the same institution, country, "
        "instrument or category.",
        f"Names (id, tab, name):\n{listing}",
        LLM_ONLY_TOOL,
        max_tokens=12000,
    )
    m = {i["id"]: i["group"] for i in out["items"]}
    return [m.get(i, f"missing-{i}") for i in df.unique_id]


def run() -> dict:
    truth = pd.read_csv(EVAL / "labels" / "creditor_entities.csv")
    truth = dict(zip(truth.name, truth.entity, strict=True))
    base = creditor_names("SEN")
    df = normalize(base)
    names = list(df.name)
    results = {}
    results["exact_match_baseline"] = pair_scores(names, list(df.raw_clean), truth)
    raw_pairs = splink_pairs(df.assign(raw=df.raw_clean), name_col="raw")
    results["splink_raw_names"] = pair_scores(names, clusters(len(df), raw_pairs), truth)
    results["llm_only_baseline"] = pair_scores(names, llm_only(base), truth)
    main = splink_pairs(df)
    results["llm_normalize_plus_splink"] = pair_scores(names, clusters(len(df), main), truth)
    results["unlabeled_names"] = sorted(n for n in names if n not in truth)
    (EVAL / "results").mkdir(exist_ok=True)
    (EVAL / "results" / "matching.json").write_text(json.dumps(results, indent=1))
    errors = []
    pred = clusters(len(df), main)
    for i, j in itertools.combinations(range(len(names)), 2):
        if names[i] in truth and names[j] in truth:
            t = truth[names[i]] == truth[names[j]]
            if t != (pred[i] == pred[j]):
                errors.append(
                    {
                        "a": names[i],
                        "b": names[j],
                        "truth_same": t,
                        "a_norm": df.canonical[i],
                        "b_norm": df.canonical[j],
                    }
                )
    (EVAL / "results" / "matching_errors.json").write_text(json.dumps(errors, indent=1))
    return results


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k != "unlabeled_names"}, indent=1))
    print("unlabeled:", r["unlabeled_names"])
    _ = clean  # imported for callers
