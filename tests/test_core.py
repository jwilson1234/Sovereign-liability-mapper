"""Unit tests that need no database or network."""

from __future__ import annotations

import ast
from pathlib import Path

from slm.config import Settings
from slm.extract.tables import Row, grounded, iso_date
from slm.resolve.creditors import clean
from slm.restructure.engine import bilateral_flows, classify, npv

ROOT = Path(__file__).resolve().parents[1]


def _row(text: str) -> Row:
    return Row(
        creditor_raw="x",
        creditor_type="bilateral",
        is_subtotal=False,
        metric="stock",
        period_end="2023-12-31",
        amount=0,
        amount_text=text,
        unit="bn",
    )


def test_secret_not_in_repr():
    s = Settings(anthropic_api_key="sk-secret-value")
    assert "sk-secret-value" not in repr(s)


def test_grounding_accepts_french_format():
    assert grounded(_row("13 854"), "Dette publique totale 14 255,0 100% 13 854 3%")
    assert grounded(_row("2 536,23"), "Eurobonds 2 536,23 18%")


def test_grounding_rejects_missing_number():
    assert not grounded(_row("9 999"), "Eurobonds 2 536,23 18%")


def test_iso_date():
    assert iso_date("26/03/2032") == "2032-03-26"
    assert iso_date("2028") is None


def test_clean_strips_sub_row_marker_and_accents():
    assert clean("dont : EXIM Chine") == "exim chine"
    assert clean("Crédits à l’exportation") == clean("Crédits à l'exportation")


def test_scope_rules():
    assert classify({"type": "multilateral"})["scope"] == "out"
    assert classify({"type": "bond", "guarantee": "IDA"})["rule"] == "R4"
    assert classify({"type": "bilateral"})["scope"] == "in"


def test_bilateral_npv_matches_debt_justice():
    assert abs(npv(bilateral_flows()) - 3.23) < 0.02


def test_no_secrets_committed():
    for p in ROOT.rglob("*"):
        if p.is_file() and ".git" not in p.parts and p.suffix in {".py", ".md", ".yml", ".toml"}:
            assert "sk-" + "ant-" not in p.read_text(errors="ignore"), p


def test_service_layer_has_docstrings():
    tree = ast.parse((ROOT / "slm" / "service.py").read_text())
    for node in tree.body:
        if (
            isinstance(node, ast.FunctionDef)
            and not node.name.startswith("_")
            and node.name != "cite"
        ):
            assert ast.get_docstring(node), node.name
