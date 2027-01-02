---
name: adelaide-house-prices
description: "Look up house sale counts and median sale prices in AUD for a metropolitan Adelaide suburb in South Australia. Returns the latest published quarter alongside the same quarter last year. Excludes individual addresses, valuations, units and regional towns."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Department for Housing and Urban Development, South Australia"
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
  thecolab.source_url: "https://data.sa.gov.au/data/dataset/metro-median-house-sales"
  thecolab.allowed_domains: "data.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide median house sales

From the skill folder, supply the whole suburb name. Matching ignores case.

```bash
python3 scripts/cli.py "West Beach"
python3 scripts/cli.py Norwood --json
```

- Report the suburb, source City label, calendar quarter, number of house
  sales and median price in Australian dollars. `current` is the latest
  published quarter and `prior_year` is the same quarter a year earlier.
- Some suburbs repeat under several City labels with identical figures.
  Preserve all labels and never add those counts together. `meta.total`
  counts matching rows. A blank pair is unknown (null in JSON). A suburb
  absent from the workbook gives an error.
- The [Valuer-General](https://valuergeneral.sa.gov.au/News-and-Publications/publisheddataandstatistics)
  cautions that small samples and the types of houses sold can affect
  medians. These figures cannot value an individual property.

Cite the South Australian Department for Housing and Urban Development,
[Metro median house sales](https://data.sa.gov.au/data/dataset/metro-median-house-sales)
and the linked workbook. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
applies. Data is selected and reformatted. See [source notes](references/source-notes.md)
for release selection, dates and checks.
