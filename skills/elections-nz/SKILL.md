---
name: elections-nz
description: "Official New Zealand general election results from the Electoral Commission: who won the 2026 election, seats and party votes, electorate winners, majorities and every candidate's votes, plus 2017, 2020 and 2023 results with turnout, and party donations, election expenses and reporting rules. Does not cover local elections, polls, voter-level data, or MPs who joined or left after election day."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://elections.nz/stats-and-research/"
  thecolab.allowed_domains: "elections.nz,www.elections.nz,electionresults.govt.nz,www.electionresults.govt.nz,archive.electionresults.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Elections NZ

Use the read-only Python CLI to retrieve and filter records exposed by the official first-party source.
Every command supports `--json`, bounded requests, stable exit codes, source URLs and retrieval timestamps.

## Commands

```bash
# seats and votes by party
python3 scripts/cli.py results --year 2026 --json
# party votes only
python3 scripts/cli.py party-vote --year 2026 --json
# one electorate: winner, majority, candidate votes and party votes
python3 scripts/cli.py electorate "Hutt South" --year 2026 --json
# turnout by electorate (2017, 2020 and 2023; not available here for 2026)
python3 scripts/cli.py turnout --year 2023 --json
# successful candidates by name
python3 scripts/cli.py candidate "David Seymour" --year 2026 --json
# discover party donation returns
python3 scripts/cli.py donations --party "Green" --json
# discover candidate expense returns
python3 scripts/cli.py expenses --candidate "Bretherton" --json
# query Commission-published annual donation/loan aggregates (optional party filter)
python3 scripts/cli.py finance-aggregates [PARTY] --kind annual --year 2025 --json
# query Commission-published election-expense aggregates
python3 scripts/cli.py finance-aggregates [PARTY] --kind expenses --year 2023 --json
# retrieve exact source-wording rules (optional topic filter)
python3 scripts/cli.py finance-rules [TOPIC] --kind annual --year 2025 --json
```

Add `--limit N` (1–100) to bound any command. Human output is the default.

## Coverage and interpretation

- Only Electoral Commission outcomes are authoritative.
- Preserve preliminary versus official status and publication date.
- Finance aggregates retain reporting period, metric and missing-value context. Donation, loan, expense, expense-limit and broadcasting metrics remain distinct.
- Reporting rules preserve source wording and mentioned amounts. Unknown effective dates stay unknown; this output is not legal advice.
- Finance aggregation uses only the Commission's published party-summary tables. It never extracts donor/contributor names, addresses or donor-level records, and never recomputes totals from detailed schedules.
- `expenses` reads only the first page (20 returns) of the 2023 candidate list, so no match does not mean no return was filed.
- Do not derive voter-level profiles or political persuasion.

### 2026 General Election

- Figures come from the Commission's results pages. Each answer gives the page's own status
  (`official` or `preliminary`) and update note. On 22 December 2026 the page said the numbers were
  updated on 8 December after recounts in Hamilton East and Wairarapa.
- Every table is checked against its printed total, so a cut-off or changed page fails (exit 6).
- `turnout` returns `not_available` (exit 7): these pages do not give it, and this skill does not check whether the detailed files,
  due by 29 January 2027, are out.
- `electorate` has every candidate's votes. The pages don't give losing candidates' parties.
- `candidate` lists successful candidates only, and list MPs as well as electorate winners.
- The site can refuse automated requests, and always refuses some networks outside New Zealand. The
  skill then returns `blocked` (exit 4) with the page link. It does not try to get around the check.

### Earlier elections and finance

Result commands support the 2017, 2020, and 2023 general elections, parsing the Commission's published `/statistics/csv/` tables from its results archive (`archive.electionresults.govt.nz`), falling back to the original results host only on HTTP 404 (earlier 2005–2014 archives use the legacy `e9` layout and fail explicitly as unsupported years). If every official location answers 404 for a supported year the command fails with `export_not_found` (exit 6), never an empty or transient-outage result. Existing `donations` and `expenses` commands continue to return matching first-party return documents. `finance-aggregates` returns structured party-summary facts; `finance-rules` returns scoped official wording. A valid unmatched filter is an empty success, while source-layout or amount drift fails explicitly.

## Reuse terms

The 2026 results pages say "Copyright © Electoral Commission New Zealand" and give no reuse licence, so
treat reuse terms as unconfirmed.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — deterministic repository contract audit
- `scripts/test_finance.py` — aggregate-only, adversarial and CLI-state tests
- `scripts/test_results_2026.py` — 2026 page totals, status, blocks and unpublished figures
- `scripts/smoke_test.py` — parser fixture and bounded live probe
- `tests/fixtures/overall-results.csv`, `turnout.csv`, `winning-candidates.csv`, `finance.html`, `finance-annual.html` and `finance-expenses.html` — scrubbed export-specific fixtures
- `tests/fixtures/results-2026-overall.html` — trimmed 2026 party table
- `references/source-notes.md` — feasibility, provenance and source limits
