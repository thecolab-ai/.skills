---
name: nsw-algae-alerts
description: "Check WaterNSW algal alerts for New South Wales, Australia, by site name or code. Returns the map colour, sample time, cyanobacteria and potentially toxic counts and biovolumes where published. No swimming or drinking water advice, bloom forecast or guarantee of current conditions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "WaterNSW"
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
  thecolab.source_url: "https://nula.waternsw.com.au/arcgis/rest/services/External_Maps/AlgalAlerts/FeatureServer/0"
  thecolab.allowed_domains: "nula.waternsw.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WaterNSW algal alerts

Look up published site labels and measurements on the
[NSW algae map](https://www.waternsw.com.au/water-services/water-quality/algae-alerts).
Run in this directory.

```bash
python3 scripts/cli.py --site "Lake Hume"
python3 scripts/cli.py --site N57 --json
```

Search by part of a site name or an exact site code, case insensitive.
For names published with @, searches such as `Nepean River at Penrith` also work.
Report the matched names and codes. A search for Lake Hume can miss sites
called Hume Dam. The feed can omit unreported blooms and non-public storages.
No matches is an error. A missing site or a green label cannot confirm safety.

- Give the map colour and **last sample time** for each site. Times use
  Australia/Sydney with seasonal offset. Mention older samples. The 14-day
  flag is a display precaution, independent of WaterNSW's classification.
- Counts are cells/mL. Biovolumes are mm³/L. Potentially toxic cells and
  total cyanobacteria are separate measures. Null means unknown.
- The map also lists dominant toxic species, latitude, longitude and site
  usage where available. A listed use gives no assurance of suitability.
  Report any `meta.field_warnings` for invalid optional fields. These fields
  appear as null while the dated sample remains available.
- Report any `meta.skipped_count` and the affected sites in `meta.skipped`.
  An incomplete feed with no usable match is an error.
- Include the source URL, UTC retrieval time and **© State of New South Wales
  through WaterNSW**. These are published records only. Current water quality,
  drinking and swimming suitability are unknown.

## Terms

[WaterNSW copyright](https://www.waternsw.com.au/copyright) allows reuse for
any purpose with the above copyright notice on all uses. The [map service](https://nula.waternsw.com.au/arcgis/rest/services/External_Maps/AlgalAlerts/FeatureServer)
is labelled Class 1, Unrestricted (Public Unclassified). See
[source notes](references/source-notes.md).
