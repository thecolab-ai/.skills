---
name: nz-dunedin-cruise-buses
description: "Find the extra Orbus Route 14 buses between Port Chalmers and Dunedin city on cruise ship days, with departure times in each direction, by date or ship. Also shows visits where the council says no extra buses are needed and days it expects to be busiest. Use for cruise passengers, Port Chalmers commuters and ship-day bus questions. Does not cover the normal Route 14 timetable, live bus tracking, fares, ship arrival times, or private shuttles."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Otago Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.orc.govt.nz/orbus/travel-with-us/using-the-bus/cruise-ships"
  thecolab.allowed_domains: "www.orc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin cruise day buses

Extra Orbus Route 14 trips between Port Chalmers and Dunedin city, from Otago Regional Council's
[cruise ship pages](https://www.orc.govt.nz/orbus/travel-with-us/using-the-bus/cruise-ships).

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py days --date 2026-12-31 --json
python3 scripts/cli.py days --ship "Grand Princess" --extra-only --json
python3 scripts/cli.py days --from 2027-01-01 --to 2027-01-07
python3 scripts/cli.py months --json
```

- `days` lists ship visits from today to the end of the published tables, unless you give dates.
- `--extra-only` leaves out visits with no extra buses.
- `months` lists the months that have a table. The council adds months as the season goes on.

## Answering

- Give both directions if the person has not said which way. Times are New Zealand time.
- Buses run for the day, not for one ship. If several ships are in, look at every visit that date.
- Say that extra buses may change or be cancelled when a ship is late or cancels, and give the table's
  `page_updated` date. This is a plan, not live running information.
- `extra_buses: false` is the council's own "No extra buses needed". The normal Route 14 still runs.
- A date in a month with no table is an error, not a day without buses.
- `expected_busiest_day` marks days the council expects to be its busiest.
- For ship arrival times use `dunedin-cruise-ships`. For the normal timetable use `gtfs-nz`.

## Terms

© Otago Regional Council. The [terms](https://www.orc.govt.nz/privacy-and-tscs) allow personal, informational
and not-for-profit use, with a prominent acknowledgement of the council's copyright.

See [source notes](references/source-notes.md) for the page layout.
