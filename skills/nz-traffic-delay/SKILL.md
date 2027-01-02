---
name: nz-traffic-delay
description: "Look up daily traffic delay in New Zealand cities and districts from NZTA’s 2026 Evidence Pack. Returns daily network delay hours and average seconds of delay per kilometre by territorial authority or region. Published statistics only, no live congestion or route estimates."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EP513TAwithDetails/FeatureServer/73"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Traffic delay by New Zealand city or district

From this skill folder with Python 3.10+ and the repository library, run
one lookup against the [NZTA Evidence Pack 2026 delay layer](https://www.arcgis.com/home/item.html?id=4af2256cd32b41e89a2cb1abc8908ede).

```bash
python3 scripts/cli.py --authority Auckland
python3 scripts/cli.py --region Wellington --json
python3 scripts/cli.py --authority Kawerau --json
```

Search by a name fragment ignoring case and macrons or by exact three-digit
authority code. Omit filters for all 67 authorities. Regions select rows
by the source label. “Auckland Region” also matches “Auckland”.
Report the count and names of skipped rows when `partial` is true. This table has no regional or national totals.

Report each authority with its **daily network delay in hours** and
**average daily delay in seconds per kilometre**. NZTA compares observed
travel with the hour of lowest average travel time on each link. The
measure uses TomTom travel time data and traffic counts for state highways
and local roads. Null values mean unknown. `rank_del_km` is the published
per-kilometre rank. Preserve gaps and ties. No record had rank 1 at verification. Avoid treating the network
total as a single trip or the published statistics as current conditions.

Cite measure 5.1.3, the source URL, edition and UTC retrieval time.
2026 identifies the dataset edition. The observation dates and time
zone are unspecified. The layer edit timestamp describes the export.

Credit NZ Transport Agency Waka Kotahi. The linked item has no specific
reuse licence. Check permission for redistribution and commercial use,
including any rights to underlying third-party data. The MIT licence
covers the code. See [source notes](references/source-notes.md).

The ArcGIS service returned HTTP 403 for robots.txt even though the public layer was readable.
