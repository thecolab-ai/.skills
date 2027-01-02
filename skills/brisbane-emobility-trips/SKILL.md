---
name: brisbane-emobility-trips
description: "Look up monthly shared e-scooter, e-bike and combined trip counts in Brisbane, Queensland, Australia by year or month. Excludes private devices, operator breakdowns and live availability."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/e-mobility-trip-numbers"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane shared e-scooter and e-bike trips

Run from this folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --period 2025-03
python3 scripts/cli.py --period 2025 --json
python3 scripts/cli.py --json
```

- Use `--period YYYY-MM` for one month or `YYYY` for monthly records in
  a year. Omit it for all published months, newest first. Check coverage
  before describing a year as complete. Brisbane uses AEST (UTC+10).
- Quote the three published trip counts separately. If `counts_agree`
  is false, flag the discrepancy and preserve the council's combined
  count. Trips can include repeat users. Private devices are outside scope.
- Include the source URL, coverage through `latest_data`, update date,
  UTC retrieval time, warning and returned and total row counts. If
  `partial`, give the count and details of skipped rows and any missing
  months in the full export. Never fill gaps with zero.

[Council e-mobility trip numbers](https://data.brisbane.qld.gov.au/explore/dataset/e-mobility-trip-numbers/)
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit council using the returned attribution, link the licence and note
changes. Counts are converted to integers and checked for agreement.
See [source notes](references/source-notes.md).

The [data portal's robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the dataset metadata and export paths.
The rule for `User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
