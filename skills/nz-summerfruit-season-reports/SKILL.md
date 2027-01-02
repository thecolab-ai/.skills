---
name: nz-summerfruit-season-reports
description: "What Summerfruit NZ's latest season reports say about cherry, apricot, peach, nectarine and plum growing conditions in Central Otago and Hawke's Bay: fruit set, crop load, maturity, how early or late the harvest looks, growing degree days, rainfall and evapotranspiration. Lists the dated bulletins, quotes the passages for a region or topic, and reads the rainfall and evapotranspiration table for the named weather stations. Use for how the summerfruit or stonefruit season is going. Not live weather, forecasts, irrigation or harvest advice, prices or export kilograms (use nz-summerfruit-export-loadings)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "farming"
  thecolab.source_owner: "Summerfruit New Zealand"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.summerfruitnz.co.nz/industry"
  thecolab.allowed_domains: "www.summerfruitnz.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Summerfruit NZ season reports

Dated bulletins from Summerfruit NZ's technical manager on how cherries and stonefruit are developing in
Central Otago and Hawke's Bay, from the
[Summerfruit NZ industry pages](https://www.summerfruitnz.co.nz/industry). A few come out each season, at no fixed interval.

```bash
python3 skills/nz-summerfruit-season-reports/scripts/cli.py reports --json
python3 skills/nz-summerfruit-season-reports/scripts/cli.py observations --region hawkes-bay --json
python3 skills/nz-summerfruit-season-reports/scripts/cli.py observations --report all --region central-otago --topic "fruit set" --json
python3 skills/nz-summerfruit-season-reports/scripts/cli.py observations --report 2026-11-11 --topic cherry
python3 skills/nz-summerfruit-season-reports/scripts/cli.py stations --json
python3 skills/nz-summerfruit-season-reports/scripts/cli.py stations --region central-otago
```

- `reports`: every report on the current season's page, with its date and PDF link.
- `observations`: quoted passages. By default those in the latest report that name a region. `--topic`
  searches every passage for a word or phrase, singular or plural. Crop load, fruit set and maturity may be in an earlier
  bulletin than the latest, so use `--report all` for "how is the season going".
- `stations`: rainfall and evapotranspiration (mm) by weather station, from the `since` date to about the
  report date. Not every report has this table.

## Reading the answer

- Always give the `report_date`. These are observations on that day, not today's conditions.
- `other_passages_not_shown` counts passages the filter left out. Charts and maps are pictures and are not read.
- The text and the station table are quoted as published and can differ slightly from each other.
- The December 2026 report is headed "December 2027". `warnings` says so and the listed date is used.
- Do not turn a passage into irrigation, spraying or harvest advice. The report's own water deficit
  columns are left out: send people to the PDF in `url`.

## Terms

© Summerfruit NZ, all rights reserved. No open licence and no written ban on automated reading was
found, and there is no robots.txt. Credit Summerfruit New Zealand, quote briefly and link the PDF.
Do not republish whole reports.

Layout, traps and tests: `references/source-notes.md`. Code: `scripts/cli.py`, and `scripts/pdf_text.py` reads the PDFs.
