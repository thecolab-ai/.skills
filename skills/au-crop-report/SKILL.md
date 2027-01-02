---
name: au-crop-report
description: "Look up Australian winter and summer crop area, yield and production forecasts in the latest quarterly ABARES Australian Crop Report. Includes national and selected state tables for crops like wheat, barley, canola, cotton and rice. Excludes prices, paddock forecasts and historical series."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Crop Report

Run from the skill folder to read the latest [ABARES release](https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report).
Use the summary tables for selected major broadacre crops. A missing crop,
state or season means no matching HTML row. Never substitute zero.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --region nsw --season summer --crop cotton
python3 scripts/cli.py --crop wheat --json
```

All filters apply together. Regions are `au` (national table when published),
`qld`, `nsw`, `vic`, `sa` and `wa`. Winter tables cover those five states.
Only Queensland and NSW have summer state tables. Crop matches a
case-insensitive fragment. Use “sorghum” to include both labels.

Quote the edition, original table heading, crop year and note together.
Headings may say forecasts or estimates. The results are subject to revision.
The note gives the comparison year and basis for yields, which can differ
for cotton. Area is in **thousand hectares**, yield in tonnes per hectare
and production in kilotonnes. Keep percentage changes as published.
Cotton lint and cottonseed share area. Do not sum those areas or add
national rows to state figures.

Credit the Department of Agriculture, Fisheries and Forestry, ABARES,
Australian Crop Report, edition and source URL. The [copyright notice](https://www.agriculture.gov.au/about/copyright)
applies CC BY 4.0 to department material unless otherwise specified.
Third-party material may need separate permission.
See [source notes](references/source-notes.md) for coverage and freshness.
