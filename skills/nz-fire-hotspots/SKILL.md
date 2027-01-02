---
name: nz-fire-hotspots
description: "List satellite heat detections (hotspots) over mainland New Zealand from NASA FIRMS files with approximate 24-hour, 48-hour or 7-day windows, near a point or in a box. Use for \"has a satellite seen heat near Twizel\", \"fire hotspots in Canterbury this week\" or \"map recent hotspots\". A detection is not a confirmed fire, and none does not mean no fire. Not for emergencies, fire bans (use nz-fire-season) or fire service callouts (use fenz-incidents-nz)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NASA LANCE FIRMS"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://firms.modaps.eosdis.nasa.gov/data/active_fire/"
  thecolab.allowed_domains: "firms.modaps.eosdis.nasa.gov"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fire hotspots

## Commands

```bash
python3 skills/nz-fire-hotspots/scripts/cli.py detections --limit 10
python3 skills/nz-fire-hotspots/scripts/cli.py detections --lat -44.26 --lon 170.10 --radius-km 50 --window 7d --json
python3 skills/nz-fire-hotspots/scripts/cli.py detections --bbox 171,-44.5,173.5,-42.5 --window 48h --format geojson
```

`detections` options:

- `--lat N --lon N [--radius-km N]` (default 25 km) or `--bbox minLon,minLat,maxLon,maxLat`;
  with neither, all of mainland New Zealand and nearby sea
- `--window 24h|48h|7d` — which NASA file to read. File windows are approximate; the
  "24h" file can reach back about 40 hours
- `--satellite noaa-20|noaa-21|modis` — repeat for more than one. The default is
  NOAA-20 and NOAA-21
- `--limit N` (default 50, newest first), `--json`, `--format geojson`

## Answering

- **Say "heat detection", not "fire".** Permitted burns, factories and steel mills show
  up too. The 7-day files repeat detections at -37.20, 174.72, which looks like the
  Glenbrook steel mill.
- **No detections does not mean no fire.** Satellites pass a few times a day and can
  miss small, brief or cloud-covered fires.
- **It is not live.** Give `detected_at` in New Zealand time as well as UTC. The newest
  pass over New Zealand can be many hours old.
- If someone may be in danger, tell them to call 111.
- If `meta.partial` is true, a satellite's file could not be used
  (`satellites_not_checked` gives the error), or the search circle reaches east of 180
  degrees, past the file's coverage (`area_not_covered`).
- Position is the centre of a pixel: 375 m for NOAA satellites, 1 km for MODIS.
- `confidence` is low, nominal or high for NOAA satellites and 0 to 100 for MODIS. It
  rates the detection, not whether it is a wildfire. `fire_radiative_power_mw` is heat
  output in megawatts.
- The Chatham Islands are not covered.

## Terms

NASA lists the product as free and open with no use constraints. Credit NASA LANCE
FIRMS, and pass on its disclaimer when you share the data:
https://www.earthdata.nasa.gov/data/projects/lance

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — files, terms evidence and failure rules
