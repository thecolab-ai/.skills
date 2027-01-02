---
name: nz-waikato-bus-coverage
description: "Find which BUSIT buses go along a street or past an address in Hamilton and the wider Waikato, New Zealand, and which of them have a stop there. Also lists the routes at a bus stop, the stops on a route (Raglan, Orbiter, Meteor, Te Awamutu, Cambridge, Northern Connector) and the destination signs shown on the bus. Route map only: no timetable, next bus, live arrivals, disruptions, fares or journey planning. For times use gtfs-nz, for fares waikato-bus-fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "transport"
  thecolab.source_owner: "Waikato Regional Council"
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
  thecolab.source_url: "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_BUS_STOP/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waikato Bus Coverage

Read Waikato Regional Council's public BUSIT map: the [bus stops](https://www.arcgis.com/home/item.html?id=b268f67139904eb1a9f1409222019f60)
and the route lines for [Hamilton](https://www.arcgis.com/home/item.html?id=0925f4d3cbd741e1aed7cc028f861f4b) and the
[region](https://www.arcgis.com/home/item.html?id=7c76b08732e844788af9bb26cb51219d). Run from this skill directory. Every command takes `--json`.

```sh
python3 scripts/cli.py area --near=-37.78675,175.2779 --radius-m 40
python3 scripts/cli.py area --bbox 175.2777,-37.7869,175.2781,-37.7866 --json
python3 scripts/cli.py stop 14001224
python3 scripts/cli.py stop "Anglesea St" --limit 5 --json
python3 scripts/cli.py route Raglan --json
python3 scripts/cli.py routes
```

## How to ask

- `area` needs coordinates, not a street name. `--near` is latitude,longitude, written with an equals sign because it starts
  with a minus. `--radius-m` is 10 to 2,000 metres and defaults to 100. `--bbox` is west,south,east,north.
- A wide circle also catches buses on parallel streets. Keep it small for "which buses go down this street".
- `stop` takes the stop number or part of its published name, which is usually a street address. Macrons are optional.
- `route` takes a full route name, part of one, or the route id. If several match, it lists them.

## Reading the answer

- In `area`, each record is one route. `stops_here` lists its stops inside the area. An empty list with `passes_here` true
  means the bus goes past and has **no mapped stop there**. Do not tell anyone they can board. Some rural stop names say
  `hail2ride`.
- `passes_here` false means a stop is inside the area but the drawn line is just outside it.
- `destination_signs` are the signs of the route variants through that area, or of the whole route in `route` and `routes`.
  They do not tell which direction leaves from which stop.
- `meta.latest_data` is the date the council gives its route lines, a calendar date. Stops have no date.
- An empty `area` answer means nothing is mapped there. School, tour and private buses are not on this map.
- Stops on a route are sorted by name, not in the order served.
- A partial answer names unreadable records in `meta.skipped`. Report it.

The map does not say whether a route runs on a given day, when, or whether it is disrupted or accessible.
Use `gtfs-nz` (operator `busit`) for timetables and `waikato-bus-fares` for fares.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit Waikato Regional Council. Changes made here: records are
grouped by route or stop, and macrons that the map publishes as two wrong characters are repaired.
[Esri's service terms](https://www.esri.com/en-us/legal/terms/web-site-service) prohibit systematic harvesting, so ask about one
place at a time. More detail is in [references/source-notes.md](references/source-notes.md). `scripts/smoke_test.py` checks the live source.
