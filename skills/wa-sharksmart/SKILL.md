---
name: wa-sharksmart
description: "Find recent SharkSmart WA shark sightings and tagged shark detections by beach or area in Western Australia. Returns map reports and times, without beach closure or safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "SharkSmart WA, Government of Western Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.sharksmart.com.au/shark-activity/"
  thecolab.allowed_domains: "www.sharksmart.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SharkSmart WA activity reports

Read reports from the Western Australian Government’s [Shark Activity Map](https://www.sharksmart.com.au/shark-activity/).

```bash
python3 skills/wa-sharksmart/scripts/cli.py activity --days 1 --json
python3 skills/wa-sharksmart/scripts/cli.py activity --location "Bunker Bay" --kind detection --days 30
python3 skills/wa-sharksmart/scripts/cli.py activity --kind sighting --bbox 115.5,-32.6,116,-31.4 --format geojson
```

- `--days` accepts 1, 7 (default) or 30 rolling days by **feed timestamp**.
  Results are newest first. Times are AWST (UTC+8 year round). The original
  `message` gives the observation time, which can differ from `feed_time`.
  Preserve that distinction and any earlier report dates in the text.
- `--location` matches part of a map label, ignoring case. `--kind` accepts
  `sighting` or `detection` (tagged sharks). Omit filters for the whole feed.
  Sightings can include whale carcasses. Check `species` and the message.
  Count reports only. A single animal can trigger repeated detections.
- `--bbox` uses WGS84 west,south,east,north in degrees. Local filtering
  includes points on the boundary. GeoJSON uses longitude then latitude.
  Points identify the map marker, which may be a receiver or beach sign.
- The feed has no update time or completeness guarantee. A missing report
  says nothing about safety or closures. This skill does not retrieve the
  separate warning notices. No match exits 2, blocked access 4, network
  failure 5 and a malformed, empty or stale feed 6.

## Source and reuse

[Copyright](https://www.sharksmart.com.au/copyright/) belongs to the State of
Western Australia unless otherwise stated. The site permits reproduction for
research, study or private non-commercial use with State acknowledgement and
without alteration, in addition to statutory fair dealing. No general
commercial licence is stated. The [disclaimer](https://www.sharksmart.com.au/disclaimer/)
says accuracy, currency and reliability are not guaranteed.

See [source notes](references/source-notes.md) for feed fields and limits.
`scripts/test_contract.py` runs offline with synthetic reports.
`scripts/smoke_test.py` also checks the live map.
