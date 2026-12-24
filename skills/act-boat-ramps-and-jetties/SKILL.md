---
name: act-boat-ramps-and-jetties
description: "Locate ACT Government boat ramps, jetties, piers and wharves around Canberra and Googong, Australia. Returns map points, published jetty dimensions and handrail details by suburb, name or map box. No access, navigation or launch advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "recreation"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/gudg-7rih"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT boat ramps and jetties

Read the ACT Government inventories of [boat ramps](https://www.data.act.gov.au/d/gudg-7rih) and [jetties, wharves and piers](https://www.data.act.gov.au/d/j7ex-4d6a).

```bash
python3 skills/act-boat-ramps-and-jetties/scripts/cli.py ramps --match Googong
python3 skills/act-boat-ramps-and-jetties/scripts/cli.py jetties --suburb Kingston --json
python3 skills/act-boat-ramps-and-jetties/scripts/cli.py ramps --bbox 149.05,-35.24,149.08,-35.21 --format geojson
```

- Select one inventory. Omit filters to list all its records. Combine an exact suburb or rural district with part of an asset ID, name, subtype, location or address. Case is ignored. The optional WGS84 box includes points on its boundaries (west, south, east, north in degrees). All filtering is local. GeoJSON returns longitude then latitude.
- Cite the source URL, portal update, individual edit date if known and retrieval time (UTC). Give the published asset name and point together. The address may identify only the suburb. Multiple records may share a location.
- Quote dimensions in metres where supplied. Missing fields are unknown. Report any warnings and skipped records with partial results. Some records list handrail material despite a negative or missing handrail field. Preserve both fields and describe presence as unverified.
- Coverage is limited to this ACT inventory, including its Googong records. Other owners may be absent. It cannot establish access permission, current condition, vessel suitability, launch rules or closures. See [source notes](references/source-notes.md).

Credit © Australian Capital Territory for these filtered and reformatted data. [ACT copyright](https://www.act.gov.au/copyright) generally permits reuse of its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), subject to exceptions including third-party content. Neither dataset lists a separate licence.

The ACT data portal’s robots.txt asks for one second between requests.
