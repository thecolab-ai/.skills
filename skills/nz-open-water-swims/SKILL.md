---
name: nz-open-water-swims
description: "Find open water swims across New Zealand by race name, location or month in the Ocean Swims NZ calendar. Includes published distances and backup dates. Excludes results, registrations and safety or cancellation advice."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Ocean Swims NZ"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://oceanswims.nz/"
  thecolab.allowed_domains: "oceanswims.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ocean Swims NZ

Use Python 3.10+ with network access.
Run in this directory.

~~~bash
python3 scripts/cli.py --search Orewa --month 2026-12
python3 scripts/cli.py --search Karapiro --json
~~~

Both filters are optional and combine. Search ignores case and macrons
in event and location names. “Back up”, “back-up” and “backup” match alike. The month is YYYY-MM in Pacific/Auckland.
Omit both for the entire default season, including past events. No
historical seasons, start times, entries, conditions or results.

Give the [community calendar](https://oceanswims.nz/) link, event URL,
organiser and individual calendar (.ics) links when available, date, location, distance text with units,
calendar status and notes. A backup date is only a possible alternative,
even if the feed marks it scheduled. Never infer a swim is going ahead
or that conditions are safe. Check with the organiser.

Report season, returned count against the whole season, paging, UTC
retrieval time and source cache time. Event update times are unknown.
Preserve partial warnings and skipped records. If a date or distance
is missing or malformed, leave it unknown. Never correct a printed
distance from context.

Exit 2 means invalid input or no match in a populated season,
4 access blocked or limited, 5 network failure and 6 an unverifiable
feed. Preserve stale calendar warnings. The site publishes a calendar download and an
[events API](https://oceanswims.nz/api/events). No explicit reuse
licence found. Credit Ocean Swims NZ and check before redistribution.
See [source notes](references/source-notes.md).
