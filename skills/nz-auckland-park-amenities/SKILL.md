---
name: nz-auckland-park-amenities
description: "Find Auckland parks that have the facilities someone wants together, such as a barbecue, public toilets and a playground, or list what one Auckland park has. Covers BBQs, toilets, changing rooms, playgrounds, picnic tables, drinking fountains, showers, bike stands, rubbish bins, outdoor fitness equipment, courts, dog agility and pump tracks, by local board, park name or distance from a point. Use for \"which parks in Hibiscus and Bays have a BBQ, playground and toilets?\". Does not cover opening hours, whether something is working or clean today, bookings, dog rules, parking, or parks outside Auckland."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "council"
  thecolab.source_owner: "Auckland Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/n4yPwebTjJCmXB6W/ArcGIS/rest/services/Park_Fixture_Furniture/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland park amenities

`scripts/cli.py` joins two Auckland Council asset lists,
[park furniture](https://www.arcgis.com/home/item.html?id=6791310ce58c45649be085c94bd6364f) and
[park buildings and playgrounds](https://www.arcgis.com/home/item.html?id=32650b8d6d0f4483933290faa35cddcd),
by the council's own park number.

```bash
python3 scripts/cli.py parks --has bbq --has toilet --has playground --board "Hibiscus and Bays"
python3 scripts/cli.py parks --has bbq --has toilet --lat -36.8485 --lon 174.7633 --within 2000 --json
python3 scripts/cli.py park "Mairangi Bay Beach"
python3 scripts/cli.py park 11043 --json
```

- `parks` lists parks that have **every** amenity asked for. Give at least one `--has` and an area:
  `--board`, `--name`, or `--lat` with `--lon` (`--within` 100 to 5000 metres, default 1000). With a
  point, each amenity must be within that distance, and results are nearest first.
- `park` lists everything recorded at a park, by name or council park number, with positions.
- Amenities: `bbq`, `toilet`, `changing-room`, `playground`, `table`, `drinking-fountain`, `shower`,
  `bike-stand`, `rubbish-bin`, `fitness`, `court`, `dog-agility`, `pump-track`.
- An unknown amenity or local board is an error that lists the real ones.

## Answering

- This is an asset list. It does not show whether a barbecue works, a toilet is open or a park is shut
  today. Say so.
- Items the council marks `CLSD` have `marked_closed: true`. They never count as a match in `parks`.
- `playground` matches only those labelled "Public Access". Playgrounds for exclusive use, such as at
  a childcare centre, do not match. Ones with no access stated are named in a warning.
- Amenities are matched by park number. A toilet across the road under another number is missed, so
  "no match" does not mean there is none close by.
- `label` and `description` are the council's words, often abbreviated.
- `latest_data` is the last refresh of the lists, not an inspection date.

Data is CC BY 4.0, credit Auckland Council. Its [terms](references/source-notes.md) also bar copying a
substantial amount without written consent and use in legal disputes, so ask about the parks needed and
do not page through the city. Read the source notes before changing the parser. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
