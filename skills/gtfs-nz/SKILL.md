---
name: gtfs-nz
description: "Look up scheduled bus, train and ferry times, stops, routes and route maps for NZ public transport, including holiday timetables. Covers Auckland (AT), Wellington (Metlink), Christchurch (Metro), Waikato (BUSIT), Bay of Plenty (Baybus: Tauranga, Rotorua), Hawke's Bay (goBay), Taranaki, Nelson Tasman (eBus), Whangārei (CityLink) and Otago (Orbus: Dunedin, Queenstown). Use for when is the next or last bus by timetable, does a bus run on Christmas Day, stops near a place. Timetables only: no live arrivals, delays or cancellations, no journey planning or fares. Not covered: Palmerston North, Whanganui, Gisborne, Southland."
license: MIT
compatibility: "Requires Python 3.10+ with Pacific/Auckland timezone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington,canterbury,waikato,bay-of-plenty,hawkes-bay,taranaki,nelson,tasman,northland,otago"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ public transport agencies"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gtfs.at.govt.nz/gtfs.zip"
  thecolab.allowed_domains: "gtfs.at.govt.nz,static.opendata.metlink.org.nz,wrcscheduledata.blob.core.windows.net,www.orc.govt.nz,files.mobilitydatabase.org,au-gtfs.remix.com,data.trilliumtransit.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ GTFS static timetables

Use `scripts/cli.py` for keyless NZ timetable baselines: registered feeds, stops,
routes, trips, scheduled departures and route shapes. Python stdlib only.
AT realtime departures, vehicles and alerts belong to `at-transport`, which
requires the user-supplied `AT_API_KEY`. This skill does not query realtime APIs.

## Workflow

1. Run `feeds --json` to check the registry and feed validity dates; add `--refresh` for a live download.
2. Select `--feed` from the table below.
3. Look up stops/routes first; use their exact GTFS IDs for departures/trips/shapes.
4. Check `meta.warnings`, `meta.latest_data`, `meta.truncated` and the service date before using
   results. Static departures are schedules, not predictions or proof of operation.

## Feeds

| `--feed` | Region | Reuse terms |
|---|---|---|
| `at` | Auckland | CC BY 4.0 |
| `metlink` | Wellington | Metlink GTFS Terms of Use |
| `metro` | Christchurch and Canterbury | CC BY 4.0 |
| `busit` | Waikato | Not stated |
| `baybus` | Bay of Plenty | CC BY 4.0 |
| `gobay` | Hawke's Bay | Not stated |
| `taranaki` | Taranaki | CC BY 4.0 |
| `ebus` | Nelson Tasman | Not stated |
| `citylink` | Whangārei | [Site terms](https://citylinkwhangarei.co.nz/copyright): free for government and non-commercial use; **commercial use needs Northland Regional Council's permission** |
| `orbus` | Otago | CC BY 4.0 |

`metro` is **Mobility Database's copy**, because Metro's own download needs a key.
Give the copy's date (`meta.copy.copy_date`) with any Christchurch answer.
That host's robots.txt disallows automated access to this path; check that your use is allowed.

## Commands

Run `python3 skills/gtfs-nz/scripts/cli.py <command> [flags]`.
Every command supports `--json`, `--cache-dir PATH`, and `--max-age SECONDS`
(default 86400). Every command supports `--refresh`; data queries support `--limit N` (default 100,
maximum 10000). All commands reuse fresh ZIPs unless `--refresh` is given. Expired caches are refreshed; a failed refresh is an error.

- `feeds [--feed FEED]`: verified registry, cached or live download status,
  ZIP size, table names and original `feed_info` records. Per-feed failures have
  a status and error; partial failures also add `meta.warnings`. A total outage fails
  with a non-zero exit code. Each available record reports `cached`.
- `stops --feed at [--bbox minLon,minLat,maxLon,maxLat] [--near lon,lat --radius METRES] [--format json|geojson]`:
  WGS84 stop locations; radius defaults to 500 m. Nearby results sort by distance.
  Both spatial filters may be combined. Non-spatial JSON can retain stops without
  coordinates; spatial output excludes those stops.
- `routes --feed at [--type bus|rail|ferry|tram|cable|other]`: original route columns plus `mode`.
  Standard and extended GTFS types map to these modes (including school buses);
  unrecognised types map to `other`. See source notes for the mapping.
- `trips --feed at --route ROUTE`: timetable trips, including service and shape IDs.
  Lists all published trips, not only trips operating today.
- `departures --feed at --stop STOP [--date YYYY-MM-DD] [--time HH:MM[:SS]] [--calendar-day]`:
  departures from `stop_times` joined to trips, `calendar` and `calendar_dates`.
  Date defaults to today in Pacific/Auckland; time defaults to `00:00` and is an
  inclusive minimum. Results sort by scheduled time. Parent stations include their
  child platforms. Use exact stop IDs or unambiguous stop codes. Each row has
  `local_departure`, the real NZ clock time. A date outside the timetable is an error.
- `shapes --feed at --route ROUTE --format geojson [--bbox minLon,minLat,maxLon,maxLat]`:
  one LineString per published shape, sorted by numeric point sequence. A bbox
  selects intersecting shapes and returns their complete geometry; it does not clip.

Routes accept exact `route_id` or an unambiguous `route_short_name`.
IDs can change between feed versions. Negative coordinate strings are easiest
with `--bbox=...` or `--near=...`.

```bash
python3 skills/gtfs-nz/scripts/cli.py feeds --json
python3 skills/gtfs-nz/scripts/cli.py stops --feed at --near 174.768,-36.844 --radius 500 --format geojson --json
python3 skills/gtfs-nz/scripts/cli.py stops --feed metlink --bbox=174.75,-41.30,174.80,-41.25 --json
python3 skills/gtfs-nz/scripts/cli.py routes --feed at --type rail --json
python3 skills/gtfs-nz/scripts/cli.py trips --feed at --route 101-202 --json
python3 skills/gtfs-nz/scripts/cli.py departures --feed at --stop 11814 --time 08:00 --json
python3 skills/gtfs-nz/scripts/cli.py departures --feed metro --stop 18149 --date 2026-12-25 --calendar-day --json
python3 skills/gtfs-nz/scripts/cli.py shapes --feed at --route 101-202 --format geojson --json
```

## Interpretation and output

`--date` is a **GTFS service date**, not a civil-day window. `25:10:00` means
01:10 after that service date and stays attached to that service's calendar.
For "what leaves on this date" (above all between midnight and about 3 am) use
`--calendar-day`: it adds the previous service date's after-midnight trips and
applies `--time` to the clock. Without it, a warning counts the trips left out.
It also handles both daylight saving changes: trips of the next service date that
leave after 23:00 the night before it starts, and the repeated hour when it ends.

**Damaged timetables are not saved.** Each download is checked for unreadable
values, repeated rows, broken links between its tables (such as departures of an
unknown trip), trips whose times run backwards, and calendars that run no trip on any
day the feed covers. `feeds` then reports `invalid` (exit 6 when no feed it checked is
available). A command that needs a damaged table exits 6 too. One that does not still
answers, with a warning: pass it on.

**Expired timetables are refused** (exit 5, `feeds` status `expired`); say no
current timetable is available. **Holidays:** `calendar_dates` exceptions are
applied and counted in `meta.calendar_exceptions`. When a date has no services at
all, `meta.warnings` says so. An empty list for one stop does not mean the whole
network is off.

JSON successes use `{"meta": {...}, "results": [...]}`. Spatial GeoJSON uses
`type`, `features` and the same `meta` foreign member; `--format geojson` implies
machine-readable output, including errors. Provenance lives under `meta`:
`source_url`, `publisher` and ISO UTC `retrieved_at`, plus `licence` when known.
For the mixed-source `feeds` command, records also carry each source's provenance.
`meta.latest_data` is the stated validity range as an ISO date string (start/end);
`meta.feed_info` retains source dates and version. These are validity dates, not
publication timestamps. `source_last_modified` is the upstream
file date when given. BUSIT has no `feed_info.txt`, so `latest_data` is omitted
with a warning. Licences that are not stated are omitted. Cache hits retain the original
retrieval time. `meta.total` counts all matches; `meta.returned` and
`meta.truncated` describe the output limit. Original GTFS identifiers and most
columns remain strings; spatial stop coordinates become numbers.

Departures exclude stops with `pickup_type=1`. Terminal rows remain visible with
`terminates: true`; these are terminal arrivals, so filter them out for boarding
analysis. Untimed stop_times are counted and warned about rather than interpolated.
`pickup_type` 2 (phone the operator first) and 3 (arrange with the driver) are kept, and the text answer says so. Frequency-based trips serving the selected
stop in the time asked for are unsupported (exit 7); frequency trips elsewhere or at other
times add a warning. No journey planning, realtime conditions or frequency expansion is provided.

## Resources

- Read [references/source-notes.md](references/source-notes.md) for verified
  endpoints, licences, cache/memory limits and fixture provenance.
- `scripts/test_contract.py`: deterministic CLI and GTFS edge-case checks using
  `tests/fixtures/at-sample.zip`, trimmed from the real AT feed.
- `scripts/smoke_test.py`: bounded fixture and live feed/query checks.

Default cache: `$XDG_CACHE_HOME/thecolab-gtfs-nz` (or `~/.cache/thecolab-gtfs-nz`).
Set `GTFS_NZ_CACHE_DIR` or `--cache-dir` to override it. Cache files this skill can't prove it wrote are never replaced; a warning says so. Downloads have a 10 s
socket timeout and a 50 s download deadline, a 128 MiB compressed cap and 1 GiB expanded-size cap; tables are
streamed from the ZIP without extracting files. Errors have actionable messages
and repository exit codes (2 input, 4 access, 5 network, 6 parser/cache, 7 unsupported).
