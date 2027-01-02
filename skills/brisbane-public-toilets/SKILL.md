---
name: brisbane-public-toilets
description: "Find public toilets in Brisbane, Queensland, Australia by suburb or map box. Check listed hours, access notes, accessible toilets, baby change, Changing Places, MLAK keys and payment. Does not verify current opening or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/public-toilets-in-brisbane"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane public toilets

Run `scripts/cli.py` from this folder. Choose a full suburb (exact name, ignoring case, accents, quotes and dash styles) or WGS84 map box.

```bash
python3 scripts/cli.py --suburb Greenslopes
python3 scripts/cli.py --suburb 'South Brisbane' --baby-change --limit 2 --json
python3 scripts/cli.py --bbox 153.02,-27.48,153.03,-27.46 --accessible --limit 2 --format geojson
```

- Combine `--accessible`, `--baby-change` and `--changing-places` to require
  all selected flags. The directory includes non-council facilities.
  Flags indicate reported amenities, not quantities. Null means unknown.
- A dump point or changing facility can have no listed toilet type. Keep
  that warning with the listing. For adult changing facilities include sling,
  transfer and MLAK details alongside any access notes.
- Always keep the notes on access, payment, keys and opening exceptions with
  the listing. Hours are local Brisbane AEST (UTC+10 year round). An OPEN
  prefix describes the schedule only. Current opening and access are unknown.
  Neither the Commonwealth nor this listing guarantees accuracy, currency
  or completeness. The Commonwealth accepts no risk in these respects.
- The server filters points within `--bbox minLon,minLat,maxLon,maxLat` in
  decimal degrees. GeoJSON implies machine output. Use `--json` for the
  full set of access and amenity fields.
- One page in facility ID order. Report the total. Use `--limit` (1–100,
  default 20) and `--offset` with `meta.next_offset` until null. Counts can
  change. See `references/source-notes.md` for provenance and freshness.

[Public Toilets in Brisbane](https://data.brisbane.qld.gov.au/explore/dataset/public-toilets-in-brisbane/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The council credits the Department of Health and Aged Care, Australia,
[National Public Toilet Map](https://data.gov.au/data/dataset/national-public-toilet-map)
([CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)) and ABS data.
Credit these sources with the council processing date. The council filters
to its LGA and updates suburbs. This CLI selects fields and converts flags.
robots.txt disallows automated access to this path; check that your use is allowed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live page.
