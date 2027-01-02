---
name: act-hospital-infection-rates
description: "Check Canberra and ACT, Australia public hospital Staphylococcus aureus bloodstream infection rates by hospital or estimated ACT hand hygiene percentages by audit month. Historical reporting only. No individual risk assessment, live outbreaks or hospital rankings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "health"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/namn-x5n9"
  thecolab.allowed_domains: "www.data.act.gov.au,www.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public hospital infection rates

Use [ACT Government reports](https://www.data.act.gov.au/d/namn-x5n9) for historical results in the Australian Capital Territory.

```bash
python3 scripts/cli.py infection
python3 scripts/cli.py hygiene --json
python3 scripts/cli.py infection --month 2025-10 --location university --json
```

- `infection` reports healthcare-associated Staphylococcus aureus bloodstream infections per 10,000 patient days. Select `act`, `canberra`, `north` or `university` with `--location`. Full hospital names also work, for example `--location "North Canberra Hospital"`. The unfiltered view includes the ACT rate alongside the three hospital rates. Never add rates.
- `hygiene` reports an estimated percentage for the ACT only. There are three hand hygiene audits per year. Months without audit data have no published result. Use `meta.audit_months` for the verified reporting months in this series.
- The default is the latest reporting month for the chosen measure. Use YYYY-MM for a historical report. Quote the reporting month, rate unit, location, retrieval time and any stale or partial warnings. The portal update can be more recent than either series.
- The [ACT Health Service Data Dashboard](https://www.act.gov.au/open/act-health-service-data-dashboard/infection-prevention-and-control) defines these units. The table gives no measurement window or underlying case counts. Do not interpret a reporting month as the observation window or infer an individual risk or hospital ranking.

Credit Australian Capital Territory for the filtered and reformatted data. The [ACT copyright statement](https://www.act.gov.au/copyright) generally licenses its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with exceptions including third-party material. The table lists no separate licence. See [source notes](references/source-notes.md).

The robots.txt delays are one second between data portal requests, including separate runs, and 20 seconds for the linked ACT dashboard.

A verified empty rate table exits 0 with `results: []`. Unreadable data still exits 6.
