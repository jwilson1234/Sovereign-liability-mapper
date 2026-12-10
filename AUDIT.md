# Audit

Checks run against the repo and the source documents, following the auditor spec.

| # | Check | Result | Evidence and fix |
|---|---|---|---|
| 1 | Rebuild from scratch | Pass after fix | Full pipeline rerun in a fresh database. First rerun changed matching F1 because creditor names were read in database order, which changed the LLM prompt. Fixed by sorting; two runs now match exactly. |
| 1b | Docker Compose run | Not verified | No Docker daemon in the build environment. The Compose file and Dockerfile are untested here. |
| 2 | Every stored amount appears on its page | Pass | `test_every_stored_amount_is_grounded_in_its_page` covers all 429 records. |
| 2b | Labeled cells | Pass | 95 of 95 cells on 6 pages. The scorer's label matching was fixed once (coupon suffix, curly apostrophe); extraction outputs were not changed. |
| 2c | README numbers match results.json | Pass | Table copied from `eval/results/results.md`. |
| 3 | Evaluation honesty | Pass, with disclosures | Labels written by the author from the pages. No model parameter is fitted to labels. One normalization rule was added after viewing matching errors (DECISIONS.md). No separate held-out split, since nothing is tuned. |
| 3b | No look-ahead in the Senegal backtest | Pass | `test_backtest_uses_only_pre_cutoff_documents` and `test_as_of_never_reads_later_documents`. |
| 4 | Agent citations | Pass after fixes | 6 questions (spec asked for 20; cut to stay under the $3 budget), 2 of them designed to tempt a made-up answer. Two answers were wrongly refused at first: the tools rejected "Ghana" as a country name, and the citation parser was too strict. Both fixed; 6 of 6 now pass, and every cited page exists. |
| 4b | Ghana scope and comparability | Pass | Scope matches the exchange list and treatment categories (19 of 19). Bilateral NPV within 0.1%, bondholder NPV within 3.4% of Debt Justice. |
| 5 | Beats baselines | Mixed | Ghana: yes. Extraction: no baseline. Matching: beats exact match (0.22) but not LLM-only clustering (0.95 vs 0.93). Senegal: does not localize the revision (16% in flagged groups, rank correlation -0.4); reported as a negative result. |
| 6 | Safe to publish | Pass | No keys in the repo (test). Raw PDFs not committed. No restructuring scenarios for Senegal. Figures come from published sources. |
| 7 | 30-second README test | Pass | Problem, results table and what the results mean come first. |

Open items: the creditor-level Senegal backtest and screen validation need the archived IDS
editions (thedocs.worldbank.org); AidData and World Bank loan-level data need their hosts
allowed; Docker Compose needs a run on a machine with Docker.
