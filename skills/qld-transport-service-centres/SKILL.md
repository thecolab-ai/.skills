---
name: qld-transport-service-centres
description: "Look up Queensland, Australia transport and motoring customer service centres by postcode, suburb or name. Find listed driver licensing, vehicle registration and testing services, exclusions, regular hours, access and closure notices. No live queue times or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Queensland Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/transport-csc"
  thecolab.allowed_domains: "www.data.qld.gov.au,www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland transport service centres

Use `scripts/cli.py` to look up Queensland Government transport and motoring
locations, including TMR centres, inspection sites, mobile units, police
stations and Queensland Government Agent Program (QGAP) offices.

```bash
python3 skills/qld-transport-service-centres/scripts/cli.py search Cairns --json
python3 skills/qld-transport-service-centres/scripts/cli.py search 4034 --mentions motorcycles --json
python3 skills/qld-transport-service-centres/scripts/cli.py search "Service Queensland"
python3 skills/qld-transport-service-centres/scripts/cli.py search --bbox 153.0,-27.5,153.1,-27.3 --limit 3 --format geojson
```

Search by a case-insensitive part of a name or suburb, an exact four-digit
postcode or a local inclusive point-in-box filter. Combine filters to narrow
the result. `--bbox` uses WGS84 west,south,east,north in degrees. GeoJSON
points use longitude then latitude. `--limit` defaults to 10 (1–500). Check
`meta.matched`, `returned` and `complete` before reporting all matches.

**Read the notices first.** Retired and relocated centres can still be listed.
`--mentions` searches text in services, exclusions and service, main and hours
notices. A match can mean the centre does **not** offer that service. Keep
the relevant restrictions, date exceptions, address details and centre URL.
Never infer current opening, queue time or appointment availability.

`hours` preserves the two published cells per weekday in Queensland AEST
(UTC+10 year-round). They can be opening and closing times, separate intervals
with a lunch break, or incomplete. Null means unreported. The directory
update date covers the file. Individual `listing_updated` dates can be much
older or absent. Report both where available.

The [Queensland Government dataset](https://www.data.qld.gov.au/dataset/transport-csc)
is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Queensland Government and identify any changes. See
[references/source-notes.md](references/source-notes.md) for source checks
and failure handling. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixtures and a live lookup.
