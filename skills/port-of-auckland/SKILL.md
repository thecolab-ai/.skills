---
name: port-of-auckland
description: "Look up which ships are due at NZ ports: Auckland, Tauranga, Marlborough (Picton) and Bluff (South Port). Use for which cruise ships are in Picton next week, when a vessel arrives, cargo and berth, plus live truck turn times at Auckland and the road queue at Tauranga. Current published schedules only: no past calls, ship positions or cargo tonnage. Not covered: Wellington, Lyttelton, Napier, Nelson, Otago and other ports."
license: MIT
compatibility: "Requires Python 3.10+ with Pacific/Auckland timezone data and network access for live data; stdlib only"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,bay-of-plenty,marlborough,southland"
  thecolab.category: "transport"
  thecolab.source_owner: "Port of Auckland Ltd; Port of Tauranga Limited; Port Marlborough New Zealand Limited; South Port New Zealand Limited"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public CSV download and bounded read-only HTML"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "5m default; 1h maximum; robots 24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://poal.co.nz/operations/schedules/arrivals/download"
  thecolab.allowed_domains: "poal.co.nz,www.poal.co.nz,www.port-tauranga.co.nz,portmarlborough.co.nz,southport.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ port arrivals and truck snapshots

Expected vessel calls at Auckland, Tauranga, Marlborough and Bluff, with truck
turnaround snapshots (Auckland) and road queue counts (Tauranga). These operational signals do not establish
truck counts, cargo tonnage or causation of road congestion.

Run from the repository root:

```bash
python3 skills/port-of-auckland/scripts/cli.py sources --json
python3 skills/port-of-auckland/scripts/cli.py arrivals --from 2026-12-22 --to 2027-01-05 --vessel maersk --json
python3 skills/port-of-auckland/scripts/cli.py truck-turns --json
python3 skills/port-of-auckland/scripts/cli.py summary --json
python3 skills/port-of-auckland/scripts/cli.py arrivals --port tauranga --json
python3 skills/port-of-auckland/scripts/cli.py arrivals --port marlborough --from 2026-12-28 --to 2027-01-03 --json
python3 skills/port-of-auckland/scripts/cli.py arrivals --port bluff --vessel "msc" --json
python3 skills/port-of-auckland/scripts/cli.py truck-turns --port tauranga --json
python3 skills/port-of-auckland/scripts/cli.py summary --port tauranga --max-age 0 --json
python3 scripts/run_skill.py port-of-auckland arrivals --vessel maersk
```

1. Use `sources` to find exact catalogue URLs and supported fetch commands. It reads
   the bundled registry; entries without a fetch command are discovery links only.
2. Fetch `arrivals` for the current expected-arrivals list. `--vessel` matches a
   case-insensitive substring. Each row is a vessel call; keep berth-shift rows.
3. Fetch `truck-turns` for the published snapshot. Auckland returns turn durations
   in seconds with rolling-window and observation times. Tauranga returns the
   published road queue count; it has no numeric turn duration in this HTML.
4. Use `summary` for call counts, distinct vessel names, counts by NZ date, and the
   truck snapshot. Each of its two records retains its own source provenance.

`--from` and `--to` are inclusive YYYY-MM-DD NZ calendar dates, filtered locally
on arrival or truck observation date. They filter the **current snapshot**; they
cannot request historical data. A date range without observations returns an empty
`results` array. `--port` defaults to `auckland`.

`marlborough` and `bluff` have arrivals only; `truck-turns` for them is an error
(exit 7). Cruise ships are the rows with cargo `Passengers` or `Pax`; Marlborough also
gives `passengers`. `status` is always `expected`: ships already in port or departed
are left out. An `arrival` with a date and no time means the port gave no time. A
`caveat` marks rows whose departure is listed before their arrival.
`meta.warnings` says when either schedule has not been updated for over a week.
Bluff's page gives its update time without a year, so the year comes from the listed
calls. If they do not settle it, `latest_data` is left out and a warning says so.
 No source supplies coordinates,
so spatial filtering and GeoJSON are not offered.

Data commands emit `meta` and `results` with `--json`; `scripts/provenance.py`
provides the shared envelope. Unknown data licences are omitted. Auckland arrivals
have no source update timestamp: do not treat future ETAs as `latest_data`.
Truck and Tauranga timestamps are explained in [source notes](references/source-notes.md).

Successful snapshots cache under the skill's ignored `.cache/` directory for
300 seconds. `--max-age 0` refreshes; callers may select 0–3600 seconds. Cached
results retain the original `retrieved_at`; expired results are never served
on upstream failure. Robots rules cache for up to 24 hours independently.

Every network request has a 10-second timeout and a 4 MB body bound, and is limited
to declared hosts. The CLI checks robots.txt before fetching a fresh feed; HTTP 404
means no restrictions are published. Other access failures remain errors. Respect
source terms and rate limits; do not bulk poll, scrape disallowed paths, fetch
camera images, automate exports or bypass access blocks. Public access does not
establish a reuse licence.

Validate with `scripts/test_contract.py` and run `scripts/smoke_test.py` for the
synthetic parser fixtures and six bounded live probes. Network outages are skips;
parser or schema changes fail. See [source notes](references/source-notes.md) and
[the source registry](references/sources.json) for exact URLs and limitations.
