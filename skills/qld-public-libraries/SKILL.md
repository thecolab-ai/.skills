---
name: qld-public-libraries
description: "Find Queensland, Australia public libraries by branch, council, suburb, postcode or map area. Read listed weekly opening hours, WiFi, phone and location from the State Library directory snapshot. Does not verify current opening, holiday hours or mobile stops."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "State Library of Queensland"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/public-libraries"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland public libraries

Use `scripts/cli.py` from the skill folder. Always quote the edition year.
These are directory listings. Current opening, temporary changes and public
holiday hours are unknown.

```bash
python3 scripts/cli.py --search 'Agnes Water'
python3 scripts/cli.py --search 4000 --json
python3 scripts/cli.py --bbox 145.77,-16.93,145.78,-16.91 --format geojson
```

- Search matches a case-insensitive substring in the branch name, address
  locality or library service name, or an exact four-digit postcode.
  Administration and mobile entries are excluded. Check branch type,
  especially for special collections.
- Report hours verbatim in local Queensland time (AEST, UTC+10 all year).
  Blank hours mean unknown. Preserve split hours and explicit Closed values.
  Address line 1 may be a building name. The phone is the listed contact.
- Optionally combine search with `--bbox minLon,minLat,maxLon,maxLat`.
  Local point containment includes edges, WGS84 decimal degrees.
  GeoJSON implies machine output.
- Every call checks the full snapshot. No match is an error. Read
  `references/source-notes.md` for counts, freshness and failure conditions.

[Queensland public libraries directory](https://www.data.qld.gov.au/dataset/public-libraries)
by State Library of Queensland, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the State Library and indicate filtering and reformatting.
robots.txt disallows automated access to this path; check that your use is allowed.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live branch check.
