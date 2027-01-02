---
name: geonet-nz
description: "Query GeoNet New Zealand public earthquake, volcano alert, GeoNet news, and Tilde sensor endpoints through a lightweight no-login CLI. Use when the task involves recent NZ earthquakes ('was that an earthquake?', MMI-filtered quakes), earthquake detail by publicID, how many people reported feeling a quake and how strongly, volcanic alert levels, volcanic activity bulletins, GeoNet public geohazard updates, coastal tsunami gauge water heights, or DART deep-ocean buoy readings. Leaves out quakes GeoNet has withdrawn. Covers recent quakes only, not earthquake history by place or date. Read-only; no authentication required."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "GeoNet"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://api.geonet.org.nz/"
  thecolab.allowed_domains: "api.geonet.org.nz,tilde.geonet.org.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# GeoNet NZ

## Goal

Query public GeoNet geohazard feeds with deterministic CLI commands and JSON output.

## CLI

```bash
python3 skills/geonet-nz/scripts/cli.py quakes --mmi 3 --limit 10
python3 skills/geonet-nz/scripts/cli.py quake 2026p866048 --json
python3 skills/geonet-nz/scripts/cli.py felt 2026p866048 --limit 5
python3 skills/geonet-nz/scripts/cli.py volcanoes --json
python3 skills/geonet-nz/scripts/cli.py news --limit 5
python3 skills/geonet-nz/scripts/cli.py tilde-stations coastal
python3 skills/geonet-nz/scripts/cli.py tilde-latest coastal WLGT --window 30m --json
```

Commands:

- `quakes [--mmi N] [--min-mag N] [--limit N] [--include-withdrawn] [--json]` - recent earthquakes from GeoNet's quake feed. Leaves out events GeoNet has withdrawn and reports how many (`withdrawn_left_out`)
- `quake PUBLIC_ID [--json]` - detail lookup for a publicID; `withdrawn: true` and a notice when GeoNet has withdrawn it
- `felt PUBLIC_ID [--limit N] [--json]` - public felt reports: total, count at each MMI, and the strongest report locations
- `volcanoes [--json]` - current volcanic alert levels
- `news [--limit N] [--json]` - recent GeoNet news/bulletins
- `tilde-domains [--json]` - Tilde sensor data domains (coastal tsunami gauges, DART buoys, envirosensor, geomag, gnss, ...)
- `tilde-stations DOMAIN [--json]` - stations with coordinates and series names for one Tilde domain
- `tilde-latest DOMAIN STATION [--name NAME] [--window 30m|6h|1d|2d|7d|30d] [--json]` - latest reading plus window min/max; picks the freshest series when `--name` is omitted

## Withdrawn quakes

GeoNet's automatic system sometimes publishes a quake that did not happen, then
marks it `quality: deleted`. For example 2026p946277, an "M6.4 near Kaikōura" on
17 December 2026. When a lookup says WITHDRAWN, tell the user GeoNet withdrew it
and do not quote its magnitude as a real quake. `automatic` and `preliminary`
events are not yet reviewed and can still change or be withdrawn.

## Limits

- The quake feed holds the latest 100 events, about a month at MMI 3. `feed_oldest`
  shows how far back it goes. There is no history search by place or date:
  GeoNet's history service (`service.geonet.org.nz`) disallows automated fetching
  in its robots.txt.
- Felt reports are what the public sent in a time window around the quake, not
  instrument readings. Withdrawn quakes can have felt reports too.
- Earthquake times are UTC. Magnitude has no unit, depth is in km, and MMI is
  shaking intensity.
- Terms: CC BY 3.0 New Zealand, acknowledge GeoNet (https://www.geonet.org.nz/policy).

Tilde readings are UTC. DART buoys report `water-height` only during tsunami
events; routine reporting is 15-minute `water-height`/pressure summaries, and an
offline buoy is reported with its last-transmission time rather than an empty success.

## Resources

- CLI: `scripts/cli.py`
- Smoke test: `scripts/smoke_test.py`
- API notes: `references/api-notes.md`
- Withdrawn-quake regression test: `tests/test_withdrawn.py`
