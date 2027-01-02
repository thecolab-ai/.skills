---
name: nsw-sharksmart
description: "Look up recent tagged shark detection messages by beach or receiver point on the New South Wales SharkSmart map in Australia. Returns NSW receiver labels, messages and timestamps. Excludes untagged sightings, patrol coverage, current shark locations and safety assessments."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney zoneinfo and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://map-v2.pivotanalytics.com.au/api/geojson/VR4G2?days=1"
  thecolab.allowed_domains: "map-v2.pivotanalytics.com.au,www.sharksmart.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW SharkSmart tagged shark detections

Read the one-day receiver layer from the [SharkSmart map](https://www.sharksmart.nsw.gov.au/shark-activity).
Run from this directory

```bash
python3 scripts/cli.py
python3 scripts/cli.py --beach "Yamba Beach" --json
python3 scripts/cli.py --bbox 153,-30,154,-28 --format geojson
```

- Start without filters to see available receiver labels. `--beach` matches
  a complete map beach label ignoring case. Labels can differ from the
  place names in the messages or occur at multiple receiver IDs.
  Unmatched filters give an error. Coverage is unknown.
- `--bbox west,south,east,north` tests inclusive point containment locally.
  GeoJSON uses WGS84 longitude, latitude in decimal degrees. Points locate
  receiver markers only. Preserve the message, receiver label, detection
  time (UTC and NSW AEST or AEDT), retrieval time, source link and credit.
- Always include the partial coverage warning. The layer has no overall
  update time or receiver health guarantee. `latest_data` is the latest
  matching detection. `feed_total` counts dated messages before filtering.
  Paging covers one map response. A shark can trigger repeated detections.
- This excludes untagged sightings, drone patrols and other map layers.
  No result can establish a shark's present position or beach safety.

## Reuse

© State of New South Wales. For current information go to www.nsw.gov.au.
[NSW copyright](https://www.nsw.gov.au/copyright) specifies CC BY 4.0
for covered material with exceptions for third-party content, marks and
other specified exclusions. The embedded map is third-party hosted.
Do not assume its contents are licensed for redistribution.

See `references/source-notes.md` for timestamp and count checks. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
