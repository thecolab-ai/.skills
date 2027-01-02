---
name: nz-gnss-mark-history
description: "Equipment and monument history of New Zealand GNSS (GPS) survey reference stations such as AUCK, WGTN or TAUP: which antenna, antenna height, receiver and monument were installed at a mark on a date, with published coordinates and datum. Covers GeoNet and LINZ PositioNZ continuous stations. Find marks by code, name or distance. Not for ordinary geodetic survey marks, property boundaries, coordinate conversion, RINEX data or whether a station is working now."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "GeoNet (Earth Sciences New Zealand)"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://github.com/GeoNet/delta"
  thecolab.allowed_domains: "raw.githubusercontent.com,github.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ GNSS mark history

Read GeoNet's [DELTA records](https://github.com/GeoNet/delta) for the 260 continuous GNSS reference marks it and LINZ run
or have run: coordinates, monument, antenna and receiver, each with installation dates.

```bash
python3 skills/nz-gnss-mark-history/scripts/cli.py mark AUCK --date 2015-06-01
python3 skills/nz-gnss-mark-history/scripts/cli.py mark WGTN --json
python3 skills/nz-gnss-mark-history/scripts/cli.py marks --name wellington
python3 skills/nz-gnss-mark-history/scripts/cli.py marks --near 174.78,-41.29 --radius 40 --json
python3 skills/nz-gnss-mark-history/scripts/cli.py marks --network LI --open-only --format geojson
```

- `mark CODE` gives the full history at one mark. `--date` keeps what was installed on that UTC day. Two antennas or
  receivers on one date means it was swapped that day.
- `marks` finds codes by part of a station name, network, distance from a point (longitude first, km) or `--bbox`.
  For the Chatham Islands the longitude is negative: write `--near=-176.5,-43.9`, with the equals sign.

## Reporting

- Give each item's start and end. Dates are UTC, which is 12 or 13 hours behind New Zealand time. No end means still
  installed when GeoNet last edited the record.
- **An open record does not show that a station is working or sending data.**
- Always give the datum with coordinates. Do not convert between datums. Elevation is in metres in that datum.
- Antenna height is in metres above the mark. Name the full antenna and receiver model.
- `ground_relationship` and `foundation_depth` have no stated unit.
- An empty list means nothing is recorded for that date. Null means it could not be read, and `partial` is true.

Not covered: ordinary geodetic survey marks, boundaries, radomes, firmware, observation data and live positions.

The data is under the [Apache License 2.0](https://github.com/GeoNet/delta/blob/main/LICENSE). Cite GeoNet DELTA,
DOI 10.21420/0VY2-C144, and acknowledge GeoNet and its sponsors.

Exit codes: 2 bad input or unknown mark, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the files and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live files. See
[source notes](references/source-notes.md).
