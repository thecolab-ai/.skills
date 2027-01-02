---
name: taupo-fishing-licences
description: "Look up New Zealand DOC Taupō trout fishing licence fees by duration and category, GST-inclusive amounts and definitions. No sales, eligibility decisions, Lake Rotoaira or Fish and Game licences."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "taupo"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.source_url: "https://www.doc.govt.nz/parks-and-recreation/places-to-go/central-north-island/places/taupo-trout-fishery/other-pages/licences/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Taupō fishing licence fees

Look up [DOC’s fee table](https://www.doc.govt.nz/parks-and-recreation/places-to-go/central-north-island/places/taupo-trout-fishery/other-pages/licences/) for trout fishing in New Zealand’s Lake Taupō district. Run from this folder.

```bash
python3 scripts/cli.py --period whole-season
python3 scripts/cli.py --category non-resident --json
python3 scripts/cli.py --period 24-hour --category child --json
```

Both filters are optional. Periods are 24-hour, week and whole-season. Categories are adult, child, non-resident, senior and family. An unlisted combination exits 2 and implies nothing about eligibility. Results contain GST-inclusive dollars per licence (NZD assumed), the original category label and duration. Metadata gives counts, DOC’s definitions and UTC retrieval time.

Always say the fee table is undated. The [advertised season](https://www.doc.govt.nz/parks-and-recreation/buy-a-taupo-fishing-licence-online/) is separate context. DOC’s year runs 1 July to 30 June in New Zealand. Keep the four-child limit alongside the family definitions. DOC gives no separate Adult definition in this section. Do not decide eligibility or infer what someone must purchase. Lake Rotoaira and Fish & Game areas are outside scope.

Credit the Department of Conservation. [Crown copyright](https://www.doc.govt.nz/footer-links/copyright/) applies with [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless marked otherwise. The table and definitions have been reformatted. See [source notes](references/source-notes.md).
