---
name: brisbane-food-trucks
description: "Find Brisbane, Queensland, Australia food truck and coffee cart bookings at council premium sites by date, suburb, vehicle, food category and listed dietary label. Published bookings only, no live trading or private events."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "shopping-and-food"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/bne-food-trucks-bookings/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane food trucks and coffee carts

Use the daily Brisbane City Council feed for bookings at **Council premium
locations**. These are scheduled slots. Coverage excludes other trading
locations and does not confirm attendance or last-minute cancellations.

```bash
python3 skills/brisbane-food-trucks/scripts/cli.py search --date today
python3 skills/brisbane-food-trucks/scripts/cli.py search --suburb "Brisbane City" --category Coffee --limit 3 --format json
python3 skills/brisbane-food-trucks/scripts/cli.py search --date tomorrow --json
python3 skills/brisbane-food-trucks/scripts/cli.py search --category Gelato --dietary "Gluten Free" --json
python3 skills/brisbane-food-trucks/scripts/cli.py search --bbox 153.15,-27.46,153.2,-27.42 --format geojson
```

- Default coverage is today onwards, including earlier slots today.
  Use `--date today`, `tomorrow` or a calendar date (YYYY-MM-DD) for one
  day. Dates and 24-hour times are Brisbane local (AEST, UTC+10 all year).
- Combine exact `--suburb`, partial `--vehicle` and label filters.
  `--category` matches a whole label or a slash-separated part. For
  example, `Gelato` finds `Ice cream/Gelato`. `--dietary` matches a
  whole published label. Quote these as listings only. They do not
  establish allergen safety. Missing labels are unknown.
  Case, accents, apostrophes and dash styles are ignored.
  The inclusive WGS84 `--bbox` uses
  west,south,east,north in degrees. GeoJSON points use longitude,latitude.
- Count slots. One vehicle can have consecutive bookings at the same
  location. Results sort by date, start, vehicle and suburb. The limit
  defaults to 10 (1–1000). Report matched and returned counts and use
  `meta.complete` to check for limits or skipped records. Report
  `meta.skipped_count` and affected rows in `meta.skipped` when partial.
  Flag `overlapping_location` when the same vehicle ID is also booked at
  another site during the slot, even outside the requested area.
- Give the council update date, processing time and retrieval time with
  the answer. `last_listed_date` is the latest slot in this feed. A date
  or filter with no listings returns an error. Future bookings can change.

[Booking data](https://data.brisbane.qld.gov.au/explore/dataset/bne-food-trucks-bookings/)
© Brisbane City Council, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Council and indicate changes. The [portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automatic access. robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).
