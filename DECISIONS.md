# Decisions

## Data and scope
- **External public debt only.** Domestic and regional bank debt, which was a large part of
  Senegal's hidden debt, is out of scope.
- **Backtest cutoff: 26 Sept 2024,** the first Reuters report of the audit findings. The Q1
  and Q2 2024 bulletins were created on 25 Sept 2024 (PDF metadata). They are inside the cutoff
  and contain pre-revision figures, but this is the closest call in the input set.
- **Ground truth for Senegal** is the government's own before and after: the Q1 2024 bulletin
  against the revised 2019 to 2024 bulletin, by creditor group. The IDS editions would give
  creditor-level truth but could not be downloaded here.
- **Unit label error.** Senegal's bulletin tables are headed "M FCFA" but hold billions
  (confirmed by the narrative text, for example "13 331,9 milliards" in the Q2 2023 bulletin).
  All Senegal amounts are treated as billions of FCFA.

## Extraction
- **Page selection** by table title and keyword, 17 pages in total, to keep LLM spend low.
- **Wide tables** exceeded one response; the `FOCUS` instruction limits three pages to the
  columns the analysis uses. A truncated response now raises an error instead of returning
  nothing (this bug silently dropped four pages on the first run).
- **Quarter vs full-year columns.** Section D tables print both a Q4 column and a full-year
  column dated 31 December. The analysis keeps the full-year figure when the quarters add up
  to it, an arithmetic check rather than a guess.
- **Forced tool choice** is rejected by the model, so the system prompt requires the call
  and the client errors if none is made.

## Matching
- **LLM normalization, then Splink.** French acronyms (BID, BAD, FIDA) cannot match English
  names by string similarity. One LLM call translates names; Splink scores pairs with
  m-probabilities set by hand in code, a fixed prior of 0.01, and a fixed 0.9 threshold.
  Nothing is fitted to labels.
- **Disclosed adjustment after viewing errors:** one normalization rule (dropping the
  translated "of which" sub-row marker) was added after the first evaluation run. The
  extraction scorer's label matching (coupon suffix, curly apostrophe) was also fixed after
  the first run; extraction outputs were unchanged by that fix.
- **Splink pinned below 5**, whose Linker API changed.

## Models
- **Disbursement profiles** are fitted on 16 peer countries, 1996 to 2019, excluding Senegal,
  by non-negative least squares on six lags.
- **Flag threshold:** a group is flagged when its gap exceeds 10% of its reported stock, set
  before the backtest ran.

## Foundation
Rebuilt to match the earlier Phase 1 design (pydantic-settings config with secrets hidden,
psycopg 3, Postgres 16 in Compose with a healthcheck, ruff at line length 100, pytest with an
integration marker). pgvector is not used here, so the image is plain postgres:16.
