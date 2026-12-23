---
name: nz-apiculture
description: "Read New Zealand MPI apiculture monitoring figures for registered hives, apiaries and beekeeping enterprises by region, estimated honey production and yield, and bulk honey prices paid to beekeepers. Latest annual workbook only. Excludes retail prices and current quotes."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.category: "farming"
  thecolab.source_owner: "Ministry for Primary Industries"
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
  thecolab.source_url: "https://www.mpi.govt.nz/resources-and-forms/economic-intelligence/farm-monitoring"
  thecolab.allowed_domains: "www.mpi.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MPI apiculture monitoring

Read the latest annual workbook linked under Apiculture on [MPI Farm Monitoring](https://www.mpi.govt.nz/resources-and-forms/economic-intelligence/farm-monitoring). Run from the skill folder.

```bash
python3 scripts/cli.py registrations --region Canterbury --json
python3 scripts/cli.py crop
python3 scripts/cli.py prices --json
```

- `registrations` returns Table 3 counts at 30 June. Omit `--region` for all 15 regions and three totals. Match an exact published label, ignoring case and macrons. Totals include their component regions. Never add the totals to the regions. Hives mean live colonies. Apiaries and hives are located by wintering site. MPI notes that mapping can lead to slight differences from Table 1 island figures.
- `crop` gives Table 2 estimates for the year ended 30 June. Report tonnes and kg per hive for each island and New Zealand. Yield includes non-producing hives and follows the sheet's one-decimal format.
- `prices` gives the four Table 5 bulk honey ranges paid to beekeepers for the year ended 30 June, in NZD per kg excluding GST. Beekeepers supply packaging and generally pay freight. Mānuka is supplier-identified and spans different grades. Keep the range and season together. These figures cannot establish a current quote or retail price.

Report the workbook URL, `meta.latest_data` (New Zealand reference date) and UTC retrieval time. `total` covers the selected table section and `returned` counts matches. See [source notes](references/source-notes.md) for workbook checks and attribution.

[MPI copyright terms](https://www.mpi.govt.nz/about-this-site/mpi-copyright) license Crown material under CC BY 4.0 unless otherwise stated. Third-party material is excluded. Attribute MPI and the table sources in `meta.note`. The CLI selects the final year, labels units and formats yields.
