---
name: au-superchargers
description: "Find Australian Tesla Supercharger sites listed open on Supercharge.info by state or map area, with stall counts, power in kW, other EV flags and opening dates. Community directory only, no live stall occupancy, outage checks or routing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Supercharge.info"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://supercharge.info/service/supercharge/allSites"
  thecolab.allowed_domains: "supercharge.info"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Tesla Supercharger directory

Use `scripts/cli.py` for one read of the Supercharge.info community directory.
Each call downloads the global directory, so reuse a result for follow-up
questions about the same snapshot.

```bash
python3 skills/au-superchargers/scripts/cli.py --state ACT
python3 skills/au-superchargers/scripts/cli.py --state WA --other-evs --json
python3 skills/au-superchargers/scripts/cli.py --bbox 148.9,-35.6,149.3,-35.1 --format geojson
```

- Without filters, return all Australian sites marked OPEN. Combine filters
  as needed. State codes are ACT, NSW, NT, QLD, SA, TAS, VIC and WA.
  An empty selection gives an error. Directory omissions are possible.
- `--bbox` uses inclusive point containment in WGS84 decimal degrees, west,
  south, east, north. Filtering is local. GeoJSON points use longitude first.
- Quote the community listing, opening date and retrieval time (UTC).
  The source supplies no update timestamp or live stall availability.
  The opening date has no time or zone. Preserve hours and access notes.
  Missing notes leave access conditions unknown.
- Power is site maximum in kW. Individual stalls can differ.
  `--other-evs` selects the directory's Other EVs OK flag. Vehicle-specific
  compatibility, charging fees and current uptime are unknown.

## Source and reuse

Credit [Supercharge.info](https://supercharge.info/#about). Its
[forum terms](https://forum.supercharge.info/tos) put user contributions
under CC BY-NC-SA 3.0, restricting commercial use. No separate licence
for the directory feed was found. Do not assume commercial reuse rights.
See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for
fixtures and one live directory check. `scripts/provenance.py` provides
the result envelope and spatial helpers.
