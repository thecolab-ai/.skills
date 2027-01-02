---
name: nz-running-events
description: "Look up a named New Zealand running race, fun run, trail race or multisport event in NZ Running by name or city. Returns listed dates, status, venue, surface and race labels including distances. Personal use only. No entry availability, results or confirmed start times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NZ Running"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.nzrunning.co.nz/events"
  thecolab.allowed_domains: "www.nzrunning.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Running event lookup

Find individual events in [NZ Running](https://www.nzrunning.co.nz/events).
For personal, non-commercial use only. Credit NZ Running and include the
individual listing URL with each result. Run from the repository root.

```bash
python3 skills/nz-running-events/scripts/cli.py --name "King & Queen of the Beach"
python3 skills/nz-running-events/scripts/cli.py --city Westport --name Buller --json
python3 skills/nz-running-events/scripts/cli.py --name Tarawera --on 2027-02-14 --json
```

Supply a partial event name, full listed locality, or date. Combine filters
to narrow results to ten or fewer. Matching ignores case, macrons and
typographic punctuation, and treats “and” and “&” alike.
If combining those spellings gives over ten matches, the CLI can still
show up to ten matches with the requested spelling. Report the broader
count in `meta.warning` and suggest a city or date to narrow the search.
Use current listings if examples have passed. Dates are in Pacific/Auckland.
The date filter matches anywhere in an event's published span, including
the final date. Individual races can run on different days within that span.

Always report `listing_status`, especially cancellations. Scheduled dates
are provisional directory information. Keep race labels and their units,
including team and timed formats. Missing race labels or end dates are unknown.
Report `venue` and `surface` when listed. Treat any `unreadable_fields`
as unknown and keep the event's status and dates. The venue may differ from a
race start. No registration status, organiser verification, fees or course guidance.

JSON has `results` and `meta` with source URL, UTC retrieval time, calendar
count, returned count and latest listed date among matches (`latest_data`).
The calendar count covers the single page, including any malformed events.
Report `skipped_count` and `skipped` when present. Coverage of all NZ races and
the last update date are unknown. A matching zero count and empty event list exit 0. No matches in populated lists, invalid or broad inputs exit
2. Blocks and network issues exit 4 or 5. Changed, stale or incomplete
data exits 6. Treat errors as unknown.

[Terms of use](https://www.nzrunning.co.nz/terms-of-use) require permission
for reproduction, distribution or modification. Share attributed links only.
[robots.txt](https://www.nzrunning.co.nz/robots.txt) allows assistants to read and cite public listings but excludes /wp-json/, /search/ and /api/. See [source notes](references/source-notes.md).
