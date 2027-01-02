---
name: nz-volcano-cameras
description: "Get links to the latest GeoNet volcano camera pictures and when each was taken, for Ruapehu, Ngauruhoe, Tongariro and Te Maari, Taranaki, Whakaari/White Island and Raoul Island. Also lists the last hours of pictures from one camera. Use for what a volcano looks like now, webcam photos or steam and plume pictures. Does not interpret pictures or give volcanic alert levels, eruption forecasts, ashfall, ski field cameras, or volcanoes without a GeoNet camera."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "GeoNet"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.geonet.org.nz/volcano/cameras"
  thecolab.allowed_domains: "images.geonet.org.nz,www.geonet.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand volcano cameras

Pictures from [GeoNet's volcano cameras](https://www.geonet.org.nz/volcano/cameras), normally a new one every
10 minutes.

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py latest --json
python3 scripts/cli.py latest Ruapehu --json
python3 scripts/cli.py latest "White Island"
python3 scripts/cli.py history ruapehunorth --limit 6 --json
```

- `latest` gives the newest picture from every camera, or from those that match a volcano or camera name.
- `history` lists recent pictures from one camera, newest first. GeoNet keeps about the last 100, which is
  roughly 16 hours.

## Answering

- Give the time the picture was taken with every link. `taken_at` carries the New Zealand offset, and
  `minutes_old` is its age when the answer was made.
- `image_url` from `latest` always points at the newest picture. For a link that stays with one picture,
  use `history`.
- Do not describe what a picture shows unless you have opened it. Night, cloud and a dirty lens can hide the volcano.
- Never judge volcanic activity or safety from a picture. For alert levels and bulletins use `geonet-nz`.
- Some cameras see two volcanoes, so one camera can answer for both.

## Terms

[CC BY 3.0 New Zealand](https://www.geonet.org.nz/policy). Credit GeoNet and its sponsors with any picture.

See [source notes](references/source-notes.md) for the feeds and camera list.
