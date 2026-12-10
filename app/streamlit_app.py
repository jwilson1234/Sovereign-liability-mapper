"""Streamlit UI: debt stack, discrepancies, screen, restructuring scope, review queue."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from slm import db, service

st.set_page_config(page_title="Sovereign Liability Mapper", layout="wide")
st.title("Sovereign Liability Mapper")

tab_stack, tab_gap, tab_screen, tab_scope, tab_review = st.tabs(
    ["Debt stack", "Discrepancies", "Screen", "Restructuring", "Review queue"]
)

with tab_stack:
    c1, c2 = st.columns(2)
    country = c1.selectbox("Country", ["SEN", "GHA"])
    as_of = c2.text_input("As of (YYYY-MM-DD, documents published before)", "2024-09-26")
    rows = service.get_debt_stack(country, as_of or None, limit=500)
    df = pd.json_normalize(rows)
    st.dataframe(df, use_container_width=True)
    pick = st.selectbox("Drill down to source", [""] + df.get("liability_id", pd.Series()).tolist())
    if pick:
        st.json(service.explain_liability(pick))

with tab_gap:
    r = service.find_discrepancies("SEN")
    if "groups" in r:
        g = pd.DataFrame(r["groups"]).drop(
            columns=["evidence", "citations", "known_commitments"], errors="ignore"
        )
        st.caption(f"Senegal, documents published before {r['cutoff']}. Unit: {r['unit']}.")
        st.dataframe(g, use_container_width=True)
        st.metric(
            "Revision found in flagged groups",
            f"{100 * (r['share_of_revision_in_flagged_groups'] or 0):.0f}%",
        )
    else:
        st.warning(r.get("error"))

with tab_screen:
    c = st.text_input("Country code", "SEN")
    st.json(service.get_screen_score(c))

with tab_scope:
    s = service.propose_restructuring_scope("GHA")
    st.metric("Scope accuracy vs actual perimeter", s.get("accuracy"))
    st.dataframe(pd.DataFrame(s.get("rows", [])), use_container_width=True)
    st.json(service.run_comparability_check("GHA"))

with tab_review:
    st.caption("Accept or reject a flag or match. Decisions are stored as labels.")
    kind = st.selectbox("Item kind", ["gap_flag", "creditor_match", "liability"])
    item = st.text_input("Item id")
    note = st.text_input("Note")
    a, b = st.columns(2)
    for col, decision in ((a, "accept"), (b, "reject")):
        if col.button(decision.title()) and item:
            db.insert_rows(
                "reviews",
                ["item_kind", "item_id", "decision", "note"],
                [(kind, item, decision, note)],
            )
            st.success(f"Saved: {decision} {item}")
    st.dataframe(db.query_df("select * from reviews order by created_at desc limit 50"))
