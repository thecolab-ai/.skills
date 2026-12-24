---
name: qld-rail-stations
description: "Look up train station facilities in South East Queensland, Australia. Find customer service hours, boarding and access notes, maps, car bays and notices by station, line or postcode. No live lift status or timetable."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/railway-station-facilities/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South East Queensland rail stations

Look up Queensland Rail station facilities and customer service hours in
Brisbane City Council's weekly extract. Give any station notice and age warning first.
A station can list a lift during an upgrade, or parking during a closure.

```bash
python3 skills/qld-rail-stations/scripts/cli.py search --station Central
python3 skills/qld-rail-stations/scripts/cli.py search --postcode 4105 --json
python3 skills/qld-rail-stations/scripts/cli.py search --line "Sunshine Coast" --facility Lift --limit 3 --format json
python3 skills/qld-rail-stations/scripts/cli.py search --bbox 152.95,-26.63,152.96,-26.62 --format geojson
```

- Combine at least one filter. Station is a partial name, postcode, line
  and facility are exact. Text is case insensitive. Use the published
  labels, such as `Ipswich / Rosewood` or `Accessible parking`.
  The inclusive WGS84 box is west,south,east,north in degrees.
  GeoJSON points use longitude,latitude.
- Results are alphabetical. Limit defaults to 10 (1–500). Report
  `meta.latest_data`, retrieval time, matched and returned counts.
  `complete` indicates whether all matching directory entries are included.
  Include any partial export warning with the skipped count and row numbers.
- Return customer service hours in Queensland time (AEST, UTC+10 all year),
  including public holiday text and any dated changes. Additional hours
  can describe past dates. Do not infer current opening, train times,
  service frequency, lift operation, parking vacancies or accessible routes.
- Keep the zone/access wording, step and gap notes, notices and facilities
  together. A line listing need not mean regular service. Missing details
  are unknown. Facility searches only find explicit listings. Map and
  audio links are supplied by the source and are not checked for availability.

[Railway station facilities](https://data.brisbane.qld.gov.au/explore/dataset/railway-station-facilities/)
© Brisbane City Council using Queensland Rail information,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit Council
and indicate changes. The [portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automatic access. robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).
