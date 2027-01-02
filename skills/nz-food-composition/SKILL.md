---
name: nz-food-composition
description: "Search New Zealand foods for nutrients per 100 g and per published measure from the 2021 Concise New Zealand Food Composition Tables. Historical values only, no diet advice or portion calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The New Zealand Institute for Bioeconomy Science Limited and the Ministry of Health (New Zealand)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.foodcomposition.co.nz/foodfiles/concise-tables"
  thecolab.allowed_domains: "www.foodcomposition.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand food composition, 2021 tables

Use this for historical food composition questions about the 14th edition.
For a current product label, allergy question or nutrition advice, this table
cannot establish the answer.

Run from the skill folder. Search by a name substring (case and macrons
ignored) or an exact FoodID. Select the food by its returned worksheet row,
keeping the preparation and variety. Two foods have no FoodID.

```bash
python3 scripts/cli.py search kūmara
python3 scripts/cli.py food 2671 --json
python3 scripts/cli.py food 1502
```

Each measure contains the original label, the worksheet mass in grams and
the nutrients for that mass. Keep the 100 g row separate from other measures.
Quote the source units including kJ, g, mg and µg. Energy and Energy (NIP)
are separate columns. Keep `trace`, zero and blank (null, unknown) distinct.
Do not convert, rescale or fill gaps.

Report the edition, retrieval time (UTC), source, attribution, terms and
coverage warning. The [download page](https://www.foodcomposition.co.nz/foodfiles/concise-tables)
describes 1,281 foods and 38 components. The entire first worksheet yields
1,280 foods and 34 nutrient columns. Treat coverage as partial. See
[source notes](references/source-notes.md).

## Terms

FOODfiles™ data comes from The New Zealand Institute for Bioeconomy Science
Limited and the Ministry of Health (New Zealand) on behalf of the Crown.
Access to, use and supply of this work are subject to the
[website terms](https://www.foodcomposition.co.nz/terms). The data licence
is worldwide, non-exclusive, non-transferable and royalty free. Present data
unaltered, acknowledge both owners and pass on these conditions. Protect
data integrity, report threats immediately and provide reasonable access
to the work on request. The terms include liability, indemnity and trade
conditions. The MIT licence covers code only.
