---
name: nz-import-co2
description: "Look up CO₂ 3PWLTP values for a make, model and year of manufacture in Fuelsaver’s reference file of vehicles imported into New Zealand. Covers NZ New, Japan and Other sheets, including test cycle, engine type code, tare and class. No VIN lookup, charges, fuel economy or compliance assessment."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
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
  thecolab.source_url: "https://importer.fuelsaver.govt.nz/"
  thecolab.allowed_domains: "importer.fuelsaver.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand import CO₂ reference values

Run from the skill folder with Python 3.10+ and internet access.
Each lookup downloads the current public workbook (about 4 MB when checked).

```bash
python3 scripts/cli.py nz-new Toyota RAV4 2026
python3 scripts/cli.py japan Toyota Aqua 2017 --json
python3 scripts/cli.py other Toyota RAV4 2020 --json
```

Choose one [Fuelsaver](https://importer.fuelsaver.govt.nz/) worksheet
(`nz-new`, `japan` or `other`), then give exact make and model ignoring
case and the four-digit **year of manufacture**. Quote multiword models.
No match exits 2 and means the value is unknown in that selection.

Report all groups, their row counts and the selected sheet. Include the
CO₂ 3PWLTP field in grams per kilometre, the separate test cycle, vehicle
class, tare in kilograms, engine type code and engine capacity in cubic
centimetres. Keep source codes literal. A zero is a value from the sheet.
For hybrids the capacity describes the non-electric engine.

Include the workbook link, filename date (New Zealand calendar) and
retrieval time in UTC. In JSON, meta.total counts all rows on the sheet,
matched counts matching rows and returned counts groups. Only the displayed
fields define a group. Variants can differ even within one group.
These examples of imported vehicles cannot establish a particular vehicle's
rating, consumption, charge, credit or eligibility. No individual identifiers.

© NZ Transport Agency Waka Kotahi, all rights reserved. The public file
is provided for reference. No open licence identified. Do not assume
redistribution or commercial rights. See the [linked disclaimer](https://rightcar.govt.nz/about-this-site#disclaimer)
and [source notes](references/source-notes.md).
