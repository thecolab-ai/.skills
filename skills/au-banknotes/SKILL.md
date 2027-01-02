---
name: au-banknotes
description: "Look up the monthly value of Australian banknotes on issue by denomination from 1984 or quarterly counterfeit detections and annual per-million rates from 2003. Excludes coins, genuine note counts and authenticity checks."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/a6-data-from-1984.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian banknotes by denomination

Run from the skill folder with Python 3.10+ and time zone data.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --period 1984-01
python3 scripts/cli.py --counterfeits
```

- Default [RBA A6](https://www.rba.gov.au/statistics/tables/csv/a6-data-from-1984.csv)
  gives banknotes on issue in AUD million. Select `--period YYYY-MM`
  from January 1984. The table excludes coins. Historical denominations
  outside their published periods are omitted. Use the published total
  because denomination values are rounded.
- `--counterfeits` selects [RBA A7](https://www.rba.gov.au/statistics/tables/csv/a7-data.csv).
  Use `--period YYYY-Qn` from 2003-Q1. Counts are detections in Australia
  during that quarter. PPM is the **past year** of detections per million
  genuine notes, based on average notes in circulation. Keep counts
  and rates separate. Seizures, foreign counterfeits and genuine notes
  are excluded. Late submissions can raise counts.

Both modes default to the latest observation and accept `--json`.
Report the actual observation date, publication date, source URL,
UTC retrieval time, units and coverage. Publication can lag observations
by months. A partial response lists issues across the CSV. Treat missing
values as unknown. Do not infer the authenticity of individual notes.

Credit the Reserve Bank of Australia with the publication year, as
shown in `meta.attribution`. Data and fixtures are filtered extracts.
[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
permit personal and commercial use with attribution and without any
suggestion of endorsement. The RBA prohibits improper commercial
exploitation, including misattribution and charging for access without
telling customers that the RBA publishes the data free. Third-party
material requires its own permission or applicable licence. The RBA
does not administer these figures as a financial benchmark.
See [source notes](references/source-notes.md).

RBA robots.txt excludes search and some asset paths but allows the sources used here.
