---
name: act-vehicle-models
description: "Look up vehicle makes and models by garaging suburb in Canberra and the ACT, Australia, with published counts and emissions categories. Counts of ten or fewer are suppressed. Excludes ownership, plate lookups and complete fleet totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/h4vn-y97q"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT vehicle models

Check the latest published ACT registration snapshot by garaging suburb, manufacturer,
model or emissions category. Includes trailers and motorbikes.

```bash
python3 scripts/cli.py --suburb Gungahlin --make Tesla --model "Model Y"
python3 scripts/cli.py --suburb "O'Connor" --make Mazda --json
python3 scripts/cli.py --suburb Kambah --make Toyota --emissions-category "CO2 - B" --json
```

All filters are optional and match whole source labels ignoring case. With no filters
the CLI returns all published groups. Rows are ordered by count, largest first.
Labels may contain errors. Null model or emissions fields are unknown. Keep a
published “Unrated” distinct from a missing category. Emissions categories apply only
to light vehicles since the source started recording emissions.

**Counts of 10 or fewer are suppressed.** Always describe `published_subtotal` as a
subtotal of the returned groups. Never infer zero from an absent group, estimate
suppressed counts or use these rows as a complete fleet total. The publisher warns that
other ACT registration tables can differ. The snapshot date is `meta.latest_data`
in Australia/Sydney, including daylight saving. Include that date with any answer.

[ACT Government dataset and licence](https://www.data.act.gov.au/d/h4vn-y97q).
© Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data filtered, sorted and reformatted. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
