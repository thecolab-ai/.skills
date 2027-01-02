---
name: mbie-jobs-online-nz
description: "Query official MBIE Jobs Online advertised-vacancy trends by occupation, industry, region and skill level, from the newest quarter MBIE has published. Use for \"are job ads rising or falling in Auckland\". Returns an index, not vacancy counts or job listings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.mbie.govt.nz/business-and-employment/employment-and-skills/labour-market-reports-data-and-analysis/jobs-online"
  thecolab.allowed_domains: "www.mbie.govt.nz,mbie.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# MBIE Jobs Online NZ

Use the read-only Python CLI to retrieve and filter records exposed by the official first-party source.
Every command supports `--json`, bounded requests, stable exit codes, source URLs and retrieval timestamps.

## Commands

```bash
# show latest headline resources
python3 scripts/cli.py latest --json
# filter by occupation
python3 scripts/cli.py occupation QUERY --json
# filter by industry
python3 scripts/cli.py industry NAME --json
# filter by region
python3 scripts/cli.py region NAME --json
# filter by skill level
python3 scripts/cli.py skill-level NUMBER --json
# discover an inclusive ISO date-range trend
python3 scripts/cli.py trend --from YYYY-MM-DD --to YYYY-MM-DD --json
# show methodology and series definitions
python3 scripts/cli.py definitions --json
```

Add `--limit N` (1–100) to bound any command. Human output is the default.
Malformed or reversed trend ranges fail as invalid input before the workbook download.

## Coverage and interpretation

- Advertised vacancies are not employment, hiring or unique job openings.
- Preserve index, seasonal-adjustment, revision and methodology context.
- Do not merge with job-listing counts unless definitions and deduplication are explicit.

The CLI finds MBIE's newest consolidated quarterly CSV and returns AVI rows by geography and series. Tell the user the
quarter: it is in `meta.data_quarter`. Occupation, industry, region and skill-level lookups list the newest quarter first.

- `meta.file_found_by` is `index page` or `quarterly file name`. MBIE's index page shows a bot challenge to most
  networks, so the CLI then tries the published file name for each quarter, newest first.
- A `STALE` warning means the newest file found is more than two quarters old. Say so.
- `meta.matched`, `returned` and `complete` show whether `--limit` cut the answer short.
- An unknown region, industry or occupation is an error that lists the published names.

## Terms

MBIE Crown copyright. The [copyright page](https://www.mbie.govt.nz/copyright) could not be read past the same bot
challenge, so check it before republishing the data. robots.txt allows these files.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — deterministic repository contract audit
- `scripts/smoke_test.py` — parser fixture and bounded live probe
- `tests/fixtures/jobs.csv` — deterministic official CSV-schema fixture
- `references/source-profile.json` — command schema, source allowlist and warnings
- `references/source-notes.md` — feasibility, provenance and source limits
