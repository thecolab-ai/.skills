---
name: brisbane-loading-zones
description: "Find Brisbane City Council passenger pick-up and commercial loading zone signs in Queensland, Australia by street, suburb or map box. Returns posted restrictions, times and sign directions. No live vacancies or parking permission."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/two-minute-passenger-loading-zones"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane loading zone signs

Run from the skill folder with Python 3.10+ and network access. Select
the council's [two-minute passenger](https://data.brisbane.qld.gov.au/explore/dataset/two-minute-passenger-loading-zones/)
or [commercial vehicle](https://data.brisbane.qld.gov.au/explore/dataset/commercial-vehicle-loading-zones/)
sign dataset.

```bash
python3 scripts/cli.py passenger --street "Simpsons Road" --suburb Bardon
python3 scripts/cli.py commercial --street "Wyandra" --json
python3 scripts/cli.py passenger --exact-street "Ann St" --suburb "Brisbane City" --mixed --json
python3 scripts/cli.py passenger --bbox=152.971,-27.461,152.974,-27.458 --format geojson
```

- Combine a street substring, exact suburb and inclusive WGS84 point
  box (west,south,east,north). Use `--street` for a substring or
  `--exact-street` for a complete street name including type. Both
  expand common final abbreviations such as St, Rd and Tce. A substring
  also matches the original text, so `--street "Little St"` finds
  both Little Street and Little Stanley Street. Text
  filters ignore case, accents, apostrophes and dash styles.
  Omit filters for the full selected export. GeoJSON returns longitude
  then latitude.
- Use `--asset-id` for one complete sign ID and `--mixed` for signs
  whose restriction lists passenger and commercial loading together.
  The council restriction and sign codes are included when published.
- Report sign ID, location, direction, status, restriction, additional
  text and times together. Keep school-day wording and punctuation.
  Times are local to Brisbane (AEST, UTC+10). Missing or incomplete
  times are unknown. Do not assign days to an unlabelled time range.
- Mixed signs appear in both datasets. Do not add the counts. These
  are indicative sign locations. They cannot establish bay counts, live
  availability or permission to stop. Council says to check local signs.
- Cite source URL, council update date, UTC retrieval time, returned
  and total counts. If partial, report skipped rows and IDs.

© Brisbane City Council 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit council, link the licence and note field selection, renaming and
filtering. See [source notes](references/source-notes.md).

The [data portal's robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the dataset metadata and export paths.
The rule for `User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
