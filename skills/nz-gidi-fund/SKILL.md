---
name: nz-gidi-fund
description: "Check New Zealand GIDI industrial decarbonisation projects by recipient, site, project, progress and fuel. Returns EECA approved co-funding, reported progress and estimated annual abatement in tonnes. Excludes partnership projects, actual emissions and payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Energy Efficiency and Conservation Authority"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.eeca.govt.nz/co-funding-and-support/previously-funded-projects/approved-gidi-projects/"
  thecolab.allowed_domains: "www.eeca.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# EECA GIDI project funding

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --recipient "Open Country" --site Awarua --json
python3 scripts/cli.py --recipient "Tasman Tanning"
python3 scripts/cli.py --fuel "Coal/Natural Gas"
python3 scripts/cli.py --project "heat pump" --progress "Under way" --json
```

Search the [GIDI dashboard source workbook](https://www.eeca.govt.nz/co-funding-and-support/previously-funded-projects/approved-gidi-projects/).
Omit filters for the full listing. Recipient and site match part of the text.
Fuel must match the full primary fuel label, including combined labels.
Use `--project` for text in project titles or benefits. Use `--progress`
for a full label such as `Operational` or `Under way`. Filters combine.
Matching ignores case, macrons, quotes and dash styles.

Return approved co-funding in NZD, applicant estimates of annual abatement
in tonnes, source progress label and workbook row. Keep projects at the same
site separate. Include EECA’s recipient description and project benefits
when relevant. Benefits describe the project and may be prospective.
The two GIDI Partnerships are outside this closed fund’s workbook.
No application, payment, measured savings or current status data.
EECA warns rounding can affect totals.

JSON includes matched and listed counts, workbook and publication links,
and UTC retrieval time. Quote the workbook modification timestamp
(`latest_data`, UTC). It gives no individual award date. Carry through any
staleness warning when reporting progress.

[EECA](https://www.eeca.govt.nz/co-funding-and-support/previously-funded-projects/approved-gidi-projects/)
states all rights reserved. No separate data reuse licence identified.
Credit and link to EECA. Check permission for redistribution. MIT covers
code. See [source notes](references/source-notes.md).

Report `partial`, `skipped_count` and `skipped` for unverified workbook rows.
`listed` includes them. An incomplete list with no verified matches or a
header-only sheet exits 6. No match in a verified full workbook exits 2.
