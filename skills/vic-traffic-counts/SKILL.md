---
name: vic-traffic-counts
description: "Find road traffic counters in Victoria, Australia and look up daily recorded vehicle volumes by direction and vehicle class at a telemetry site. Shows observed quarter hours. No live conditions or traffic estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Department of Transport and Planning Victoria"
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
  thecolab.source_url: "https://opendata.transport.vic.gov.au/dataset/telemetry-traffic-counts-and-classification"
  thecolab.allowed_domains: "opendata.transport.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria road telemetry

From this directory, list sites by road description or exact ID and look up
recorded vehicle counts by direction and published vehicle class.

```bash
python3 scripts/cli.py sites Hume
python3 scripts/cli.py counts 10001
python3 scripts/cli.py counts 10003 2026-12-19 --json
```

- Omit the sites search for the full telemetry directory. Descriptions use
  abbreviations such as Fwy. Search is case insensitive. Some descriptions
  are missing. The directory can include sites without observations.
- Specify a source calendar day or omit it for the newest daily file in the
  newest monthly ZIP. A missing file or site returns an error. Historical
  lookups depend on the months still listed. The site description is from
  the current directory and can have changed since that day.
- Report the date and **partial coverage** with every volume. Counts are
  sums of recorded vehicles across speed bins. Report observed quarter
  hours per heading. Missing intervals, directions or vehicle classes are
  unknown. Even 96 intervals cannot establish complete capture. Retain the
  source's four or twelve class labels. No extrapolation or live conditions.
- The time zone of the bin labels is unspecified. No conversion. Freshness
  checks use Melbourne dates (AEST/AEDT). Retrieval is UTC. `latest_data`
  is the directory update date for sites or the observed date for counts.
  `paging_complete` concerns the download only.
- Credit the Victorian Department of Transport and Planning,
  [Telemetry Traffic Counts and Classification](https://opendata.transport.vic.gov.au/dataset/telemetry-traffic-counts-and-classification),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Output groups
  and filters the source data. See [source notes](references/source-notes.md).
