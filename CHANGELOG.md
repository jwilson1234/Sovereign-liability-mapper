# Changelog

- Source check: Senegal bulletins, revised bulletin and Ghana reports downloaded. Court of
  Auditors report, IDS archive, AidData and World Bank loan-level data UNAVAILABLE (hosts
  blocked in the build environment). Deviation: ground truth switched to the official before
  and after bulletins.
- Foundation: config, Postgres schema, Compose, pytest, ruff.
- Ingestion: 323 PDF pages; 539,246 IDS rows (live API) for 24 countries.
- Extraction: 17 pages, 429 records kept, 29 rejected (all zero values). Truncation bug found
  and fixed with column focus.
- Entity resolution: LLM normalization plus Splink; exact-match and LLM-only baselines.
  Deviation: every pair of 152 labeled names is scored instead of a 300-pair sample.
- Analytics: peer disbursement profiles, Senegal creditor-group backtest.
- Screen: tier 1 signals from IDS. Deviation: validation pending the archived IDS editions.
- Restructuring: Ghana scope engine and comparability calculator.
- Evaluation: extraction 95 cells on 6 pages (spec asked for 50 pages; reduced to stay inside
  the $3 budget). Results in eval/results.
- Agent: MCP server and LangChain agent with citation enforcement.
- API, Streamlit UI with review queue, Dockerfile, CI with regression gate, AWS deploy script.
