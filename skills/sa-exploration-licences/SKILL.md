---
name: sa-exploration-licences
description: "Look up South Australian mineral and opal exploration licences by EL number or map area in SARIG. Returns commodities sought, locality, status, renewal and expiry dates and polygons. Excludes applications for new licences, mining leases and access rights."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Department for Energy and Mining, Government of South Australia"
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
  thecolab.source_url: "https://services.sarig.sa.gov.au/vector/mineral_tenements/wfs"
  thecolab.allowed_domains: "services.sarig.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian mineral and opal exploration licences

Query the Department's [SARIG mineral tenements service](https://energymining.sa.gov.au/industry/geological-survey/products-and-services/map-viewers-databases-and-services/data-services)
with Python 3 and Australia/Adelaide time zone data.

```bash
python3 skills/sa-exploration-licences/scripts/cli.py --el 7127
python3 skills/sa-exploration-licences/scripts/cli.py --bbox 138.8,-35,139.2,-34.6 --format geojson
```

- Choose an EL number without its prefix or a WGS84 map box
  (`--bbox minLon,minLat,maxLon,maxLat`). Use the equals form for negative
  first coordinates, e.g. `--bbox=-1,-20,1,-19`. SARIG applies a bounding
  box intersection query. Results can include nearby areas. Never infer
  parcel coverage. Narrow a query exceeding 50 matches.
- `--json` includes full licence geometry. `--format geojson` returns the
  same WGS84 polygons as a FeatureCollection. Areas are for the whole
  licence in the supplied units. No clipping.
- Quote the licence number, mapped status, location and commodities
  sought exactly as reported. Preserve start, expiry and renewal
  application dates separately. Flag passed expiry dates using Adelaide
  local time. No inference about legal validity, land access, ownership,
  mineral presence or renewal outcomes. Excludes new applications,
  non-active layers and production leases.
- Surface partial results and unknown fields. Give the service URL and
  UTC retrieval time. The response timestamp dates the query only.
  No layer update date is given. See [source notes](references/source-notes.md).

Credit Department for Energy and Mining, Government of South Australia,
Exploration licences (mineral/opal), with the date sourced and service URL.
[Copyright terms](https://energymining.sa.gov.au/footer/copyright) permit
reproduction with acknowledgement subject to specific terms and third-party
rights. Alteration requires permission unless separately licensed. Restrictions
apply to trademarks, the emblem, images and graphics.
