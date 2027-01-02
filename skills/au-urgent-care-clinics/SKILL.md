---
name: au-urgent-care-clinics
description: "Find Medicare Urgent Care Clinics in Australia by clinic name, suburb, postcode, state or map area. Get listed addresses, coordinates and website links from the national finder. No hours, open-now status, medical advice or wait estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Department of Health, Disability and Ageing"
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
  thecolab.source_url: "https://www.health.gov.au/find-a-medicare-ucc"
  thecolab.allowed_domains: "www.health.gov.au,services5.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medicare Urgent Care Clinic directory

Run from the skill folder with Python 3.10+.

```sh
python3 scripts/cli.py Geelong
python3 scripts/cli.py 0820 --state NT --json
python3 scripts/cli.py --bbox 146.90,-36.10,146.95,-36.06 --format geojson
```

Search text matches part of a clinic name, listed practice or address, ignoring
case, accents, apostrophes and differences in parentheses, commas, dashes or spacing.
A query consisting solely of parentheses or commas searches the clinic name
and address literally. A postcode is a text search too. Check the returned address. Combine text,
a state or territory abbreviation and a map box as needed. At least one
filter is required. The inclusive box uses WGS84 west,south,east,north
and filters points locally. GeoJSON coordinates are longitude, latitude.

The national layer is checked against its full ID list. Results sort by
state then clinic name. Give matched and returned counts. `--limit` defaults
to 20 (1–200). A true `meta.partial` signals a limit or directory issues.
Report warnings about skipped clinic IDs, incomplete practice names or unusable websites.
`skipped_count` counts excluded clinics. Clinics with a missing website stay in the results.

Give the clinic name, listed practice, address and website when supplied. Links are
returned without visiting them. Null means no usable link. Include the
source, UTC retrieval time and **layer edit** time in `meta.latest_data`.
This directory cannot confirm present operations, hours, availability,
fees or waits. Do not infer the closest clinic or advise where to seek care.

Source — [Australian Government clinic finder](https://www.health.gov.au/find-a-medicare-ucc).
The Department of Health, Disability and Ageing publishes the
[Medicare Urgent Care Clinics map data](https://www.arcgis.com/home/item.html?id=4dd0e3190b4c48e9a9c3df93d2b06525)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the
department and note filtering and reformatting. The department's
[website copyright](https://www.health.gov.au/using-our-websites/copyright)
restricts general site content to unaltered personal or internal use and
prohibits commercial use unless otherwise indicated. This lookup uses only
the separately licensed map data. See [source notes](references/source-notes.md).

Health excludes search and administrative pages in robots.txt. The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
