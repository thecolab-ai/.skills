---
name: vic-camera-fines
description: "Look up Victoria, Australia road safety camera fines by site, road, lane or camera system in the latest published quarter. Returns infringement counts and AUD fine values. Mobile and distracted driver systems have totals only. Excludes personal fines, payments and live camera locations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Cameras Save Lives"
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
  thecolab.source_url: "https://www.vic.gov.au/fines-location"
  thecolab.allowed_domains: "www.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria road safety camera fines

Use the latest workbook in the [quarterly fines by camera and system
listing](https://www.vic.gov.au/fines-location). The figures can lag
by several quarters. Quote the offence date range in Australia/Melbourne,
the site and lane text or system name, the infringement count and the
nominal value in Australian dollars. Retrieval time is UTC.

```bash
python3 scripts/cli.py sites 'Avalon Road Bridge'
python3 scripts/cli.py sites 'Warrigal Road and Batesford Road' --json
python3 scripts/cli.py systems --json
```

- `sites` requires a substring of the published site description. It
  can match different directions, suburbs or lanes. Keep them separate.
  `systems` accepts an optional substring of a system name. Both ignore case.
- Mobile and distracted driver and seatbelt detection systems have totals
  only. Missing site rows cannot establish zero offences. No match exits 2.
- System totals include the listed sites. Never add those rows together.
  JSON includes the workbook's statewide total and notes. Counts may
  change with withdrawals or reissues. Values include operator onus
  infringements and can change on nomination. They do not measure receipts.
- Results follow sheet order. Report `matched`, `returned` and `partial`
  when using `--limit` (1–500, default 25). The full sheet is checked first.
  `latest_data` is the quarter end. The skill flags quarters more than
  365 days old.

## Access and attribution

Credit Cameras Save Lives,
[DataVic quarterly fines by camera system](https://discover.data.vic.gov.au/dataset/road-safety-camera-network-fines-by-camera-system-quarterly)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Indicate changes including filtering and conversion of workbook rows.
Space requests two seconds apart. For the spreadsheet, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md) for validation and access.
