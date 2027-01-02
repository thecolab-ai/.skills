---
name: nz-school-retention
description: "Look up what percentage, and how many, New Zealand school leavers stayed at school to age 17, by region and leaving year from 2015. Ministry of Education retention figures for Northland, Auckland, Canterbury and the other regions, or all of New Zealand. No single schools, districts, ethnicity or gender breakdowns, NCEA results, attendance or current rolls."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://figure.nz/table/S95Ii0XJeDDSNmYm"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# School leavers who stayed to age 17

Reads the Ministry of Education's yearly retention figures from the table republished by
[Figure.NZ](https://figure.nz/table/S95Ii0XJeDDSNmYm).

Run from this directory:

```bash
python3 scripts/cli.py figures --region Northland
python3 scripts/cli.py figures --region "New Zealand" --from 2015 --show percentage --json
python3 scripts/cli.py figures --year 2024 --show percentage
python3 scripts/cli.py options --json
```

## Reading the answer

- Without `--year`, the latest leaving year. Use `--year YYYY`, or `--from` and `--to`.
- Without `--region`, all 16 regions, New Zealand and `N/A` (no region recorded).
- `--show percentage` is the retention rate as published; `--show number` is how many leavers it is.
- **The 2025 figure is for people who left between 1 March 2025 and 28 February 2026.** `period` has the dates.
- The base is that year's school leavers, not everyone aged 17 and not the current roll.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- Regions only. For a district, a school, or results by ethnicity or gender, say that this skill does not have them.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries once more. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Ministry of Education figures, republished by [Figure.NZ](https://figure.nz/table/S95Ii0XJeDDSNmYm) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.
