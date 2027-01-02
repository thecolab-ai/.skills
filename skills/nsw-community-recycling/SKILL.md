---
name: nsw-community-recycling
description: "Find NSW Community Recycling Centres in Australia by council, place, household item or map area. Read EPA listings for addresses, hours, item categories and site restrictions. Excludes Household Chemical CleanOut events, business waste and live opening or acceptance checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Environment Protection Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/household-recycling-overview/find-crcs-or-hcco"
  thecolab.allowed_domains: "www.epa.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Community Recycling Centres

Run from the skill folder. These are household services. The directory
includes a mobile service as well as fixed centres. Always show the full
site notes with restrictions, eligibility, booking and holiday information.

```bash
python3 scripts/cli.py --council Albury
python3 scripts/cli.py --place Artarmon --item Paint --json
python3 scripts/cli.py --bbox 150.9,-33.95,151.3,-33.8 --limit 2 --format geojson
```

- Combine case-insensitive filters. `--council` matches part of the EPA's
  council or regional organisation label. `--place` searches names and
  descriptions including addresses. Neither establishes residency eligibility.
- `--item` matches a whole household item category such as `Car batteries`
  or `Motor oils`. Singular forms such as `car battery` and `gas bottle`
  also work. Use `--item "embedded batteries"` for sites explicitly marked
  "Embedded Battery Site" in the notes. Household batteries are a separate
  category. The EPA lists broad categories. Actual acceptance,
  quantities and current opening are unknown. Excludes CleanOut events.
- Include any per-site `warnings` about inconsistent displayed and linked
  phone numbers. Neither number is verified. `directions_url` is the EPA's
  published map link when available. It is never followed.
- Times are local to the site, including daylight saving where applicable.
  The page update date does not date each listing. Preserve all exceptions and any warnings.
  Missing notes mean hours and restrictions are unknown. Address searches
  may miss these centres.
- `--bbox minLon,minLat,maxLon,maxLat` selects map points in WGS84 decimal
  degrees. A mobile service point does not indicate a drop-off location.
- Results are ordered by name. Report the total and use `--limit` (1–100,
  default 20) with `--offset` from `meta.next_offset` until null.

[EPA finder](https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/household-recycling-overview/find-crcs-or-hcco),
© State of New South Wales through the NSW Environment Protection Authority 2026.
[CC BY 4.0 with exceptions](https://www.epa.nsw.gov.au/About-us/Contact-us/Website-service-standards/copyright)
including third-party content, personal information, branding and separately
licensed material. Retain the attribution and copyright notices. This skill
selects and reformats published listings. It makes no bookings.

See `references/source-notes.md` for completeness and date handling. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

Robots.txt excludes /search/ and does not disallow this directory.

An empty directory is unverified and exits 6. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.
