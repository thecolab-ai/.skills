---
name: nz-bay-of-plenty-geothermal-bores
description: "Look up geothermal bores on Bay of Plenty Regional Council's bore register: depth, casing, recorded temperature, use, drilling date and whether a bore is listed as active, shut, grouted or decommissioned. Use for geothermal or hot-water bores around Rotorua, Lake Rotoiti or Kawerau by bore reference (RR347), geothermal field, place on the map or nearest to a point. Does not cover cold or warm water bores, water take consents (use nz-water-takes), live temperatures, geysers, drilling permission, or other regions such as Taupō."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "energy"
  thecolab.source_owner: "Bay of Plenty Regional Council"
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
  thecolab.source_url: "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/WellBoreLocations/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty geothermal bores

`scripts/cli.py` reads the geothermal records (about 600) in the council's
[Well/Bore Locations](https://www.arcgis.com/home/item.html?id=fce8273f90b247c089c80dd94921eb68)
register.

```bash
python3 scripts/cli.py bore RR347
python3 scripts/cli.py bores --field Rotorua --state Grouted --limit 10
python3 scripts/cli.py bores --lat -38.137 --lon 176.254 --within 500 --json
python3 scripts/cli.py bores --bbox 176.23,-38.16,176.27,-38.12
python3 scripts/cli.py counts
```

- `bore` returns one record by council reference.
- `bores` lists records. Filters combine: `--field` (geothermal field name, or `none` for records
  without one), `--state` (the register's bore status), a WGS84 `--bbox` west,south,east,north, or a
  point with `--within` metres, nearest first. `--limit` and `--offset` read further pages.
- `counts` gives the number of bores by geothermal field and status. It shows every value the two
  filters accept. Any other value is an error.

## Answering

- Depths are metres, casing diameter is millimetres, temperature is °C. `null` means the register has
  no value. Never report it as zero or shallow.
- **`temperature_c` is one recorded value with no date.** It is not today's temperature, and most
  records have none. Quote any `check` note: a few published values (such as 0, 283, 315 and 800 °C) cannot be right.
- 106 bores have no geothermal field recorded, and most of those sit in or around Rotorua city. So
  `--field Rotorua` misses bores that are there. For "near here" questions use a point or box.
- `bore_status` and `record_status` are separate columns in the register and can differ. Give the
  first and mention the second when they disagree.
- `drilled` is the drilling date. `register_updated` is only the date the row was last loaded.
- The register does not show whether a bore may be used, drilled or bought.

The data is [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/): credit the council and
share values unaltered. Read [source notes](references/source-notes.md) before changing the parser.
Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
