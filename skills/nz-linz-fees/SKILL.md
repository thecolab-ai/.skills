---
name: nz-linz-fees
description: "Look up New Zealand LINZ survey and title fees for Landonline searches, title lodgement, new titles and cadastral survey plans. Compare published manual and electronic fees including GST. No instrument code schedule, fee calculations, document orders or title records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.linz.govt.nz/products-services/landonline/landonline-fees-and-charges/survey-and-title-fees"
  thecolab.allowed_domains: "www.linz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LINZ survey and title fees

Read [Survey and title fees](https://www.linz.govt.nz/products-services/landonline/landonline-fees-and-charges/survey-and-title-fees).
Search for a case-insensitive phrase in a product or description, or omit it
to list all six fee tables. LINZ sometimes returns an empty reply to cloud
servers. Use a home connection if this happens.

```bash
python3 skills/nz-linz-fees/scripts/cli.py "title search" --json
python3 skills/nz-linz-fees/scripts/cli.py "unit titles" --json
python3 skills/nz-linz-fees/scripts/cli.py "resubmission" --json
```

Omit `--json` for text. Each result preserves the product, table heading,
published fee labels and values in NZD including GST. A blank cell is
`null` (unknown). Keep “n/a”, “No fee” and hourly charges with expenses
distinct. Some tables have no manual column. Use the complete product wording
and `meta.survey_notes` for per-parcel qualifications and definitions.
Do not add fees or infer a specific instrument code from a search result.

`listed` counts all lines, `total` the matches. `latest_data` is the displayed
page update date. Effective dates are unknown. Retrieval is UTC.
This excludes instrument-specific schedules, waiver decisions, professional
charges and access to Landonline itself.

This work includes Toitū Te Whenua Land Information New Zealand data licensed
by Toitū Te Whenua Land Information New Zealand for re-use under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
[Crown copyright](https://www.linz.govt.nz/copyright) unless otherwise specified.
The CLI extracts, reformats and filters tables. Retain attribution.
See [source notes](references/source-notes.md).

LINZ robots.txt excludes /search/, which this lookup avoids.
