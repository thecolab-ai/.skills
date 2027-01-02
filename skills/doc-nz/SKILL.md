---
name: doc-nz
description: "Look up New Zealand Department of Conservation (DOC) places and warnings: current track, hut and region alerts and closures; every DOC hut, campsite and track by name or distance, with bunks, facilities, dog rules and open/closed state; 1080 and other poison operations laid, planned or proposed on DOC land; recreational hunting areas; Great Walk booking spaces. Use for questions such as is this track closed, what huts are near here, can I take my dog, has 1080 been laid here, can I hunt there. Does not cover private or council land, make bookings, or say whether a place is safe."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.source_url: "https://www.doc.govt.nz/"
  thecolab.allowed_domains: "bookings.doc.govt.nz,doc.govt.nz,prod-nz-rdr.recreation-management.tylerapp.com,services1.arcgis.com,www.doc.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC NZ

## Goal

Query live Department of Conservation New Zealand alerts, huts, campsites, tracks, poison operations, hunting areas and Great Walk availability through a small deterministic CLI with human-readable and JSON output, without login or booking actions.

## Use this when

- A user asks whether a Great Walk hut or campsite has spaces for a date range
- A user wants DOC Great Walk booking status or booking windows
- A user asks for current DOC track, hut, campsite, park, or region alerts
- A user wants a quick DOC track description with active alerts
- A user asks what huts, campsites or tracks are near a point, or which allow dogs
- A user asks whether 1080 or another poison has been laid or is planned on DOC land
- A user asks which DOC areas are open, restricted or closed to recreational hunting
- A workflow needs machine-readable DOC hut, campsite, or Great Walk data

## Do not use this for

- Booking, modifying, holding, cancelling, or paying for DOC reservations
- Login, customer accounts, payment, checkout, or basket workflows
- Private booking data, personal itineraries, or account-specific prices
- Non-DOC accommodation or non-New Zealand public land
- Safety-critical trip decisions without checking DOC directly before travel

## Preferred workflow

1. Run `scripts/cli.py` with the narrowest subcommand that answers the task
2. Use `great-walks` to resolve DOC Great Walk place ids and booking windows
3. Use `availability` for date-grid availability on a Great Walk name/place id or facility id
4. Use `alerts --region <region>` for current regional DOC alerts and closures
5. Use `track <name>` for a DOC page summary plus page-level alerts
6. Use `places` for any DOC hut, campsite or track; `huts` searches only about 200 booking places
7. Use `pesticides --near LAT,LON` for poison. Never report an empty result as "safe" or "no 1080 here"
8. Use `--json` for agent chaining, comparisons, and reports

## CLI

Run with:

```bash
python3 skills/doc-nz/scripts/cli.py <command> [flags]
```

### Commands

- `great-walks [--json]` - list Great Walks, public booking window, ids, and open/closed booking status
- `huts [--region text] [--query text] [--limit N] [--json]` - list popular public DOC booking places and filter locally
- `huts --great-walk <name-or-id> [--from DATE] [--to DATE] [--nights N] [--accommodation NAME] [--direction ID_OR_NAME] [--json]` - list Great Walk hut/campsite facility ids with an availability grid
- `availability <name-or-id> [--from DATE] [--to DATE] [--nights N] [--accommodation NAME] [--direction ID_OR_NAME] [--json]` - Great Walk availability by walk name/place id, or facility id from `huts --great-walk`
- `alerts [--region REGION] [--limit N] [--json]` - list DOC alert regions, or every current alert for one region
- `track <name> [--json]` - track or booking-place description with DOC page alerts where a DOC page is linked; `alerts_status: unknown` means no alerts section was found, not "no alerts"
- `places [--type hut|campsite|track|all] [--query TEXT] [--near LAT,LON --radius-km N] [--dogs] [--open] [--limit N] [--json]` - every DOC hut (about 960), campsite (330) and track (3,270)
- `pesticides [--near LAT,LON --radius-km N] [--status laid|planned|proposed|all] [--pesticide NAME] [--query TEXT] [--limit N] [--json]` - poison blocks on DOC land, nearest first
- `hunting (--query TEXT | --near LAT,LON --radius-km N) [--status permitted|restricted|prohibited] [--limit N] [--json]` - recreational hunting areas

## Examples

```bash
python3 skills/doc-nz/scripts/cli.py great-walks --json
python3 skills/doc-nz/scripts/cli.py huts --query campsite --limit 10 --json
python3 skills/doc-nz/scripts/cli.py huts --great-walk routeburn --from 2026-11-01 --nights 1 --accommodation Hut --json
python3 skills/doc-nz/scripts/cli.py availability "Milford Track" --from 2026-11-01 --nights 3 --json
python3 skills/doc-nz/scripts/cli.py availability 2864 --from 2026-11-01 --nights 1 --json
python3 skills/doc-nz/scripts/cli.py alerts --region fiordland --limit 5 --json
python3 skills/doc-nz/scripts/cli.py track "Routeburn Track" --json
python3 skills/doc-nz/scripts/cli.py places --type hut --near=-37.04,175.71 --radius-km 15 --json
python3 skills/doc-nz/scripts/cli.py places --type campsite --dogs --query beach --json
python3 skills/doc-nz/scripts/cli.py pesticides --near=-38.0,176.5 --radius-km 20 --pesticide 1080 --json
python3 skills/doc-nz/scripts/cli.py hunting --query kaimanawa --json
```

## Resources

- CLI entrypoint: `scripts/cli.py`
- Map layer code: `scripts/doc_layers.py`
- API and stability notes: `references/api-notes.md`
- Source and licence notes: `references/source-notes.md`

## Reading the map-layer results

- `places`: `open` is an asset flag DOC refreshes weekly. A place can be flagged open and still have an alert, so read `alerts` as well. Unclear codes are `unknown`, never `open`. The hut layer has no dog rules.
- `pesticides`: `meta.finding` is `blocks_listed` or `none_listed`. `none_listed` is not an all-clear. The layers stop at the edge of DOC land and leave out private and council land, closed islands, and rodent control in buildings. Signs on site decide.
- DOC stores 1080 as "Sodium fluoroacetate"; `--pesticide 1080` handles that. Blocks that name no poison are always kept.
- "Laid" can also mean "about to be laid". Dates for planned and proposed blocks can change.
- `hunting`: a permit is needed even where the status is `Permitted`. Most conditions say only "Refer to DOC website", so follow `doc_page`. Many records were last changed in 2010-2011 (`record_modified`).
- Layer data is CC BY 4.0; attribute the Department of Conservation.

## Notes

- Upstream source: Department of Conservation New Zealand, including `bookings.doc.govt.nz`, `doc.govt.nz` and DOC's open map layers
- No API key, username, password, account cookie, or browser automation is required for the implemented read-only commands
- Booking availability is live public availability, not a hold or guarantee; always confirm directly with DOC before travel
- Great Walk availability is the most complete booking surface; generic DOC booking place detail endpoints were not reliable enough to expose
- Endpoint shapes can change; verify with a small live query before relying on broad workflows
- Do not use this skill for booking actions, checkout, payment, login, account access, or high-volume scraping
