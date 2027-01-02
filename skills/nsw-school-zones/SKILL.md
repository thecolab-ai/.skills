---
name: nsw-school-zones
description: "Which NSW public school intake zones cover a point or small area in Australia for Kindergarten or Years 1–12? Returns the published catchments and separate future changes by grade. No address lookup or enrolment decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "education"
  thecolab.source_owner: "NSW Department of Education"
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
  thecolab.source_url: "https://data.nsw.gov.au/data/dataset/nsw-education-school-intake-zones-catchment-areas-for-nsw-government-schools"
  thecolab.allowed_domains: "data.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public school intake zones

Run from this skill folder with K for Kindergarten or a year level from 1
to 12. Quoted grades such as "Year 9" and "Kindergarten" work too.
An attached dash as in Year–9 joins the words. Signed grades are invalid.
Use WGS84 decimal degrees, longitude first. The first example checks
a point. The second checks a box in west, south, east, north order.

```bash
python3 scripts/cli.py 9 --point 151.052 -33.805 --json
python3 scripts/cli.py K --bbox 151.2079,-33.8731,151.2081,-33.8729 --format geojson
```

The command downloads the [NSW intake zone archive](https://data.nsw.gov.au/data/dataset/nsw-education-school-intake-zones-catchment-areas-for-nsw-government-schools).
Coordinates stay local. Intersection includes edges. GeoJSON returns whole
polygons, including parts outside the box. The GDA94 to WGS84 conversion is
approximate to 3 metres. Treat locations near boundaries as uncertain.

- Report all matching records. Multiple shapes can share a school ID.
  Report `meta.skipped_count` and `meta.skipped_records` if an unreadable
  record makes the answer partial. Layer counts include skipped records.
  Keep catchment type and source priority flag without inferring a ranking.
- Primary and secondary rows have a Y in the grade column for
  `meta.snapshot_enrolment_year`. For the separate future layer, report
  `grade_value` as printed for that grade. The layer only lists some changes.
  Each matching polygon includes `grade_values` for K through 12.
  N and future zero mean that grade is absent from that polygon.
  Do not carry a school forward or infer a complete future map.
- Quote the department, source URL, coverage end date (`latest_data`), UTC
  retrieval time and any stale warning. The monthly extract can lag the
  [nightly School Finder](https://education.nsw.gov.au/school-finder).
  Coverage elsewhere is unknown. A match cannot establish enrolment.
  The department disclaims reliance including for purchases and rentals.

Credit NSW Department of Education, School intake zones for NSW government
schools, [Creative Commons Attribution](https://data.nsw.gov.au/data/dataset/nsw-education-school-intake-zones-catchment-areas-for-nsw-government-schools).
The command filters and reformats records. NSW data robots.txt excludes /search/ and /search?, blocks named crawlers including GPTBot and ClaudeBot, and permits reference use but excludes AI training. Check that your use
is allowed. See [source notes](references/source-notes.md).
