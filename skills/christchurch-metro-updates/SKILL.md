---
name: christchurch-metro-updates
description: "Look up Christchurch Metro bus detours, stop closures and service changes in Canterbury, New Zealand. Search Metro's posted notices by route code for dates, affected stops and detour map links. No live vehicle positions, trip cancellations feed or journey planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Metro Christchurch (Environment Canterbury)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.metroinfo.co.nz/timetables/updates/"
  thecolab.allowed_domains: "www.metroinfo.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Metro bus updates

Read Metro's [detours and updates](https://www.metroinfo.co.nz/timetables/updates/)
for Greater Christchurch. This is a list of published notices. It cannot confirm
whether a particular trip is running. Use `gtfs-nz` for scheduled times.

```bash
python3 skills/christchurch-metro-updates/scripts/cli.py updates --json
python3 skills/christchurch-metro-updates/scripts/cli.py updates --route 5
python3 skills/christchurch-metro-updates/scripts/cli.py updates --route Or --json
python3 skills/christchurch-metro-updates/scripts/cli.py updates --route 84 --json
```

- Start with `updates` for all listed routes. `--route` accepts a code from
  `meta.route_codes` (case insensitive). Orbiter also matches Or. When Metro
  groups 84 and 85 as ROL, either number returns the **whole group**.
  Check individual titles and directions, especially for school services.
- A route missing from the board gives exit 2 with the listed codes. There
  may still be disruptions. A route can also disappear when a notice expires.
- Keep the heading, dates, details and links together. Dates are local to
  Christchurch (Pacific/Auckland, NZST or NZDT). Notices can be for future
  changes. A blank Starts cell becomes `null`, even if the title mentions a
  date. An open end stays “Until further notice”. A past end is flagged with
  `end_date_passed`. None of these fields confirms current road conditions.
- `meta.board_total` counts notices before filtering. `meta.matched` counts
  returned notices. `complete` covers the one published board only.
  Retrieval time is UTC. The board gives no overall update timestamp.
  Links may show stop changes only visible on a map. They are returned
  without downloading maps or opening the timetables.

## Access and reuse

[Metro copyright](https://www.metroinfo.co.nz/copyright-2/) limits use of
website content to personal, informational and non-commercial purposes
unless Metro gives written permission. Attribute Metro Christchurch.
The MIT licence covers the code. No API account is needed.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live
board check. `scripts/provenance.py` builds the JSON envelopes.
