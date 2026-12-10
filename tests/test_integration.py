"""Tests against the loaded database. Run after `python -m eval.run_all`."""

from __future__ import annotations

from datetime import date

import pytest

from slm import db, service
from slm.config import SENEGAL_CUTOFF

pytestmark = pytest.mark.integration


def _db_up() -> bool:
    try:
        return db.check_connection()
    except Exception:
        return False


@pytest.fixture(autouse=True)
def need_db():
    if not _db_up():
        pytest.skip("Postgres not running")


def test_as_of_never_reads_later_documents():
    rows = service.get_debt_stack("SEN", str(SENEGAL_CUTOFF), limit=10000)
    assert rows
    for r in rows:
        assert date.fromisoformat(r["citation"]["published"]) < SENEGAL_CUTOFF


def test_backtest_uses_only_pre_cutoff_documents():
    from slm.analytics.senegal_backtest import run

    r = run()
    assert "sn_bulletin_revised" not in r["documents_used"]


def test_every_stored_amount_is_grounded_in_its_page():
    df = db.query_df(
        "select l.quote::jsonb->>'amount_text' t, p.text from liabilities l "
        "join pages p on p.doc_id=l.doc_id and p.page_no=l.page_no"
    )
    norm = lambda s: "".join(ch for ch in s if ch.isdigit())  # noqa: E731
    for r in df.itertuples():
        assert norm(r.t) in norm(r.text)


def test_citations_resolve_to_real_pages():
    rows = service.get_debt_stack("GHA", None, limit=50)
    for r in rows:
        c = r["citation"]
        hit = db.query_df(
            "select 1 from pages where doc_id=%s and page_no=%s", (c["doc_id"], c["page"])
        )
        assert not hit.empty
