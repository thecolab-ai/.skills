---
name: christchurch-te-pae
description: "Find events at Te Pae Christchurch Convention Centre in Canterbury, New Zealand. Search public events, conferences, meetings and exhibitions by name or local date for published spans and event links. Check opening times where Te Pae publishes them. No entry confirmation or bookings."
license: MIT
compatibility: "Requires Python 3.10+ with network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Te Pae Christchurch Convention Centre"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.tepae.co.nz/events.json"
  thecolab.allowed_domains: "www.tepae.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Te Pae

Run in this directory. Omit filters for the full listing. Example dates
reflect the calendar at verification and may need updating.

```sh
python3 scripts/cli.py --category public
python3 scripts/cli.py --date 2027-03-10 --json
python3 scripts/cli.py --find Michelangelo --hours --json
```

- `--category` uses the venue's filters. Choose `all`, `public` or
  `conference` (conferences, meetings and exhibitions).
- `--find` matches part of an event title, ignoring case, accents, quotes
  and dash styles. It treats & as “and”. If spelling differs, try a short
  distinctive phrase and keep the original title. `--date`
  matches the published date span, including both endpoints. These
  are Christchurch dates (Pacific/Auckland). Retrieval is UTC.
- A date match does not establish that the event runs that day.
  Spans can include holidays and closed days. Keep the event link
  and check it for exceptions, sessions and entry requirements.
  For one listing with a Te Pae link, use `--hours` for the event page's
  published Opening Times, including any closure text. Quote `opening_times`
  with `event_url`. It fails if the section or dates cannot be verified.
  External organiser and ticket links are never fetched.
- Unknown filters fail. Verified empty calendars exit 0. An empty all-events
  feed that conflicts with the calendar page exits 6.
  Report any expired calendar warning and any `skipped_count` and `skipped`
  card names. A partial list cannot establish absence. Totals cover
  the selected category before local filters. Neither private bookings
  nor all events at the venue are necessarily listed.

[Te Pae](https://www.tepae.co.nz/whats-on) claims copyright in the
site footer. No open licence or commercial reuse grant identified.
[Entry conditions](https://www.tepae.co.nz/conditions-of-entry) restrict
recording and transmission of events. See [source notes](references/source-notes.md).
