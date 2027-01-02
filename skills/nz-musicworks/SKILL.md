---
name: nz-musicworks
description: "Find MusicWorks New Zealand music shops by branch, address or region and read weekly opening hours and dated holiday exceptions. Excludes real-time open status, stock, and instrument hire."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "MusicWorks Ltd"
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
  thecolab.source_url: "https://www.musicworks.co.nz/store-locations"
  thecolab.allowed_domains: "www.musicworks.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MusicWorks NZ store hours

Use Python 3.10+ from the skill folder. This site can refuse cloud servers
with a challenge page. Run it from a home connection if blocked.

```bash
python3 scripts/cli.py Albany --json
python3 scripts/cli.py Christchurch
```

Omit the place for the whole directory. A place matches part of a name,
address or region ignoring case and macrons. There is one page. Report
the number returned and the directory total. No matches give an error.

- Return the address, directory and branch URLs, UTC retrieval time and
  branch update timestamp as published (zone unspecified). Some records
  have old update dates. Confirm critical trips with the store.
- Show regular hours in Pacific/Auckland time (NZST or NZDT). Check
  `special_hours` for dated exceptions from the local retrieval day onward.
  Keep exact years. No matching exception means holiday hours are unknown.
  Never assume a previous year's holiday schedule or infer open-now status.
- The [website terms](https://www.musicworks.co.nz/terms-and-conditions)
  reserve copyright to MusicWorks or licensors and allow only a single copy
  for private, non-commercial use. No republication.

See `references/source-notes.md` and `scripts/provenance.py` for coverage
and output details. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the fixture and live directory.
