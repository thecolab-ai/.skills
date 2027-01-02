---
name: au-audax-rides
description: "Find Audax Australia cycling rides and events in the public one-month register by region, date or name. Read listed start times and event status labels, without checking places, routes or registering."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Audax Australia"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://audax.org.au/ride/event-register/"
  thecolab.allowed_domains: "audax.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Audax Australia rides

Read the [event register](https://audax.org.au/ride/event-register/) from
this directory. Omit filters for the full default table. Combine filters
to narrow it. All commands support `--json`.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --region QLD
    python3 scripts/cli.py --on 2026-12-31 --name Panners --json

Replace the example date with a day in the current window. Dates are
YYYY-MM-DD and start times are 24-hour clock values as printed. No time
zone or offset is given. Do not convert them. Name matches a substring.
Case is ignored for names and regions. Use ACT, National, NSW, Other,
QLD, SA/NT, TAS, VIC or WA. The organising region need not be the start
location.

Quote the event ID, date, time, region, name and **entire event_status**.
A label such as “Scheduled Cancelled” includes the cancellation icon's
text. Never report that as scheduled alone. No status timestamp, place
counts, confirmed operation, routes, account access or registration.

Give the source URL, UTC retrieval time, `window_start`, `returned` and
`total`. The start is the site's From Date for its default one-month
period, not an update date. `paging_complete` covers this table only.
If `partial`, give `skipped_count` and the affected rows in `skipped`.
No match here says nothing about other dates or the wider ride calendar.

Exit 2 means invalid input or no match, 3 missing Sydney time zone
data, 4 blocked or rate limited, 5
unavailable and 6 changed or unverifiable data.

The [register footer](https://audax.org.au/ride/event-register/) states
copyright Audax Australia and all rights reserved. No open reuse licence
identified. See [source notes](references/source-notes.md).

Audax robots.txt excludes WordPress administration pages but allows this register.
