"""Creditor entity resolution across sources and languages.

Step 1 (normalize): one LLM call maps every raw creditor name to a canonical English
institution name and a creditor type. French acronyms (BID, BAD, FIDA) only become
comparable to English names (Islamic Dev. Bank) after this step.
Step 2 (match): Splink scores every candidate pair with Fellegi-Sunter weights on the
normalized name, the raw name, and the creditor type. m-probabilities are set a priori in
this file (no labels are used to fit anything); see DECISIONS.md.
"""

from __future__ import annotations

import re
import unicodedata

import pandas as pd
import splink.comparison_level_library as cll
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from slm import db
from slm.extract.llm import call_tool

MATCH_THRESHOLD = 0.9  # fixed before evaluation


def clean(s: str) -> str:
    s = s.replace("\u2019", "'")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"^dont\s*:\s*", "", s)
    s = re.sub(r"\bof which\b", "", s)  # "dont :" (of which) marks a sub-row, not a name
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def creditor_names(country: str = "SEN") -> pd.DataFrame:
    a = db.query_df(
        "select distinct 'national' as source, creditor_raw as name from liabilities "
        "where country=%s",
        (country,),
    )
    b = db.query_df(
        "select distinct 'ids' as source, creditor as name from ids_series "
        "where country=%s and series='stock' and value>0",
        (country,),
    )
    # Sorted so the LLM prompt, and therefore its cache key, is identical on every run.
    df = (
        pd.concat([a, b])
        .drop_duplicates("name")
        .sort_values(["source", "name"])
        .reset_index(drop=True)
    )
    df["unique_id"] = range(len(df))
    return df


NORM_TOOL = {
    "name": "normalize_creditors",
    "description": "Give the canonical English name and type of each creditor name.",
    "input_schema": {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "canonical_name": {
                            "type": "string",
                            "description": "Full official English name of the institution, "
                            "country, instrument or category",
                        },
                        "creditor_type": {
                            "type": "string",
                            "enum": [
                                "multilateral",
                                "bilateral_government",
                                "bilateral_agency",
                                "export_credit",
                                "commercial_bank",
                                "bond",
                                "category",
                                "other",
                            ],
                        },
                    },
                    "required": ["id", "canonical_name", "creditor_type"],
                },
            }
        },
        "required": ["items"],
    },
}


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    listing = "\n".join(f"{r.unique_id}\t{r.name}" for r in df.itertuples())
    out = call_tool(
        "resolve:normalize",
        "You normalize creditor names that appear in sovereign debt statistics, in French or "
        "English. Expand acronyms to the institution's full English name (for example BAD is "
        "the African Development Bank). Keep a country name when the row is a country. Keep "
        "aggregate rows (totals, creditor groups, instrument classes) as categories with an "
        "English description. Do not merge distinct institutions.",
        f"Normalize each name (id, tab, name):\n{listing}",
        NORM_TOOL,
        max_tokens=12000,
    )
    m = {i["id"]: i for i in out["items"]}
    df = df.copy()
    df["canonical"] = [
        clean(m[i]["canonical_name"]) if i in m else clean(n)
        for i, n in zip(df.unique_id, df.name, strict=True)
    ]
    df["ctype"] = [m[i]["creditor_type"] if i in m else "other" for i in df.unique_id]
    df["raw_clean"] = df.name.map(clean)
    return df


def _settings(name_col: str) -> SettingsCreator:
    name = cl.CustomComparison(
        output_column_name=name_col,
        comparison_levels=[
            cll.NullLevel(name_col),
            cll.ExactMatchLevel(name_col).configure(m_probability=0.80),
            cll.JaroWinklerLevel(name_col, 0.95).configure(m_probability=0.12),
            cll.JaroWinklerLevel(name_col, 0.88).configure(m_probability=0.05),
            cll.ElseLevel().configure(m_probability=0.03),
        ],
    )
    ctype = cl.CustomComparison(
        output_column_name="ctype",
        comparison_levels=[
            cll.NullLevel("ctype"),
            cll.ExactMatchLevel("ctype").configure(m_probability=0.9),
            cll.ElseLevel().configure(m_probability=0.1),
        ],
    )
    return SettingsCreator(
        link_type="dedupe_only",
        probability_two_random_records_match=0.01,
        comparisons=[name, ctype],
        blocking_rules_to_generate_predictions=["1=1"],
        retain_intermediate_calculation_columns=False,
    )


def splink_pairs(df: pd.DataFrame, name_col: str = "canonical") -> pd.DataFrame:
    linker = Linker(df[["unique_id", name_col, "ctype"]], _settings(name_col), db_api=DuckDBAPI())
    linker.training.estimate_u_using_random_sampling(max_pairs=1e5, seed=7)
    p = linker.inference.predict(threshold_match_probability=0.0).as_pandas_dataframe()
    return p[["unique_id_l", "unique_id_r", "match_probability"]]


def clusters(n: int, pairs: pd.DataFrame, threshold: float = MATCH_THRESHOLD) -> list[int]:
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for r in pairs[pairs.match_probability >= threshold].itertuples():
        parent[find(r.unique_id_l)] = find(r.unique_id_r)
    return [find(i) for i in range(n)]


def resolve(country: str = "SEN") -> pd.DataFrame:
    df = normalize(creditor_names(country))
    pairs = splink_pairs(df)
    df["cluster"] = clusters(len(df), pairs)
    return df


# block_on is re-exported for callers that add blocking rules on larger inputs.
__all__ = ["resolve", "splink_pairs", "clusters", "normalize", "block_on"]
