---
name: nz-athletics-events
description: "Find Athletics New Zealand track and field, cross country, road and trail events by date, title, venue or category. Returns calendar times and event links, not start lists, entry status or results."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Athletics New Zealand"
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
  thecolab.source_url: "https://athletics.org.nz/events/"
  thecolab.allowed_domains: "athletics.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Athletics New Zealand events

Run from the skill folder with Python 3.10+ and network access.

~~~bash
python3 scripts/cli.py --from 2027-01-01 --to 2027-01-31 --search Colgate
python3 scripts/cli.py --from 2026-01-01 --to 2026-12-31 --search "Night of 5's" --json
~~~

Both dates are inclusive. **Both start and finish must fall within the
range** (1–366 days). For events spanning a given day, widen the range
on both sides and check the returned dates. Omit the search for all
listings, including overseas events. Search is a local substring of a
title, venue, address, city, country, location note or category. It ignores
case, macrons, apostrophes and dash variants and matches “&” with “and”.

When the structured city is absent, `location_note` can quote a location
from a recognised line in the event description. Attribute it to the
description and keep it separate from `venue`, `address` and `city`. Search
does not cover the rest of the description. A place can still be missed.

Report the calendar dates, event URL, venue where listed, last edit
time if known and UTC retrieval time. Times use Pacific/Auckland with
NZST or NZDT offsets. These are calendar windows, including for overseas
events. Never infer race starts, overseas local times, entry availability
or whether an event went ahead. All-day listings give dates only.
Check individual pages for changes and cancellations.

Give returned count against the API total before local filtering and
whether paging finished. Flag partial results and skipped rows. Exit 2
indicates invalid input or no match, 4 blocked or limited access, 5 a
network failure and 6 unverifiable data.

[Calendar](https://athletics.org.nz/events/) copyright © Athletics New
Zealand. Its footer Terms & Conditions link points back to the same page.
No open reuse licence found. Check permission before redistributing.
See [source notes](references/source-notes.md).
