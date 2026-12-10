"""FastAPI endpoints mirroring the MCP tools."""

from __future__ import annotations

from fastapi import FastAPI

from slm import service

app = FastAPI(title="Sovereign Liability Mapper")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/stack/{country}")
def stack(country: str, as_of: str | None = None, limit: int = 200):
    return service.get_debt_stack(country, as_of, limit)


@app.get("/liability/{liability_id}")
def liability(liability_id: str):
    return service.explain_liability(liability_id)


@app.get("/discrepancies/{country}")
def discrepancies(country: str):
    return service.find_discrepancies(country)


@app.get("/gap/{group}")
def gap(group: str):
    return service.explain_creditor_gap(group)


@app.get("/unmapped/{country}")
def unmapped(country: str):
    return service.estimate_unmapped_debt(country)


@app.get("/compare")
def compare(creditor: str):
    return service.compare_sources(creditor)


@app.get("/restructuring/scope/{country}")
def scope(country: str):
    return service.propose_restructuring_scope(country)


@app.get("/restructuring/comparability/{country}")
def comparability(country: str):
    return service.run_comparability_check(country)


@app.get("/screen/{country}")
def screen(country: str):
    return service.get_screen_score(country)


@app.post("/ask")
def ask(question: str):
    from slm.agent.agent import ask as agent_ask

    return agent_ask(question)
