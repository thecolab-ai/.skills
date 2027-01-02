---
name: au-airline-performance
description: "Look up monthly Australian domestic flight delays, on-time arrivals and departures, scheduled and flown sectors and cancellations by airline or directional route in BITRE statistics. Covers reporting airlines and selected routes only. No live flight status or international flights."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics (BITRE)"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/domestic-airline-on-time-performance"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian domestic airline performance

Use `scripts/cli.py` for one BITRE reporting month. With no filters it returns
the latest published network counts by operator plus the industry aggregate.

```bash
python3 skills/au-airline-performance/scripts/cli.py --json
python3 skills/au-airline-performance/scripts/cli.py --route Sydney-Melbourne --json
python3 skills/au-airline-performance/scripts/cli.py --month 2026-05 --airline Jetstar
```

- Use `--month YYYY-MM` for history. These are Australian reporting months,
  without time-of-day or zone conversion. Retrieval times are UTC.
- Use the exact directional port pair (city names joined by a hyphen) and/or
  `--airline` with a published name. Matching ignores case. Qantas and
  QantasLink are separate. Request `--airline "All Airlines"` for only the
  combined row. **Never add that row to the airline rows.**
- Counts are flight sectors. On time means before 15 minutes after the scheduled
  gate time. Cancellations are services removed within seven days of departure.
  Network totals cover reporting airlines. Individual routes are a changing
  competitive subset. Missing routes are unknown.
- JSON includes `meta.latest_data` (newest month in the file), `total` and
  `complete` (matching rows from one full CSV, no paging). Read each result's
  `month` and convey its `warnings`. Preserve nulls as unknown and avoid
  reconstructing counts. A default query fails if the series lags by more
  than three calendar months. An explicit historical month remains available.
- Errors exit 2 for invalid or unmatched queries, 4 for blocks, 5 for network
  failures and 6 for malformed, incomplete or stale data.

[BITRE on data.gov.au](https://data.gov.au/data/dataset/domestic-airline-on-time-performance)
publishes this dataset under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Retain `meta.attribution` with reused data and indicate changes. The
[site terms](https://data.gov.au/about#terms-of-use) require lawful use and
attribution without implying endorsement. See [source notes](references/source-notes.md)
for coverage and verification.
