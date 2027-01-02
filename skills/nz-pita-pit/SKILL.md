---
name: nz-pita-pit
description: "Find Pita Pit New Zealand branches by name, suburb, address or map area and retrieve their listed phone, map pin and operating hours. The undated directory cannot confirm today's opening, holiday changes, delivery or menu prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Pita Pit New Zealand"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.pitapit.co.nz/store-locator"
  thecolab.allowed_domains: "www.pitapit.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pita Pit New Zealand branches

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py Greenlane --json
python3 scripts/cli.py "Manukau South"
python3 scripts/cli.py "Wyndham St" --json
python3 scripts/cli.py Rotorua
python3 scripts/cli.py "Great South Road" --json
python3 scripts/cli.py --bbox 174.78,-36.95,174.86,-36.88 --format geojson
```

Search a branch name or listed address by substring. Case, macrons and common
punctuation differences are ignored. Road and Rd, Street and St, Drive and Dr,
Avenue and Ave, Lane and Ln, and Mount and Mt match. A suburb or postcode
works only when present in the text.
No match in a populated directory is an error. Add `--json` for structured output. `total` counts
matches and `directory_count` counts branches on the complete page.
Report `meta.partial`, `skipped_count` and the names and reasons in `skipped`
when a branch cannot be verified. No verified match on a partial page exits 6.

`coordinates` is the published map pin in longitude, latitude order or null.
Use `--bbox minLon,minLat,maxLon,maxLat` alone or with a search term for
local WGS84 point containment including boundaries. Missing pins are
skipped for area searches. `--format geojson` returns a FeatureCollection.
A pin does not establish a street address.

Report the weekly hours text as published in Pacific/Auckland time.
Keep grouped weekdays and any unclear times as written. The operator
warns that hours may temporarily change. Confirm with the branch for
specific dates or holidays. Null means the address, phone or hours are
unknown. The directory is undated. Retrieval time is UTC.

The [store locator](https://www.pitapit.co.nz/store-locator) links to
[promotion terms](https://www.pitapit.co.nz/terms-and-conditions) and a
[privacy policy](https://www.pitapit.co.nz/privacy-policy). No separate
directory reuse licence was identified. Credit and link to Pita Pit.
MIT covers the code. See [source notes](references/source-notes.md).
