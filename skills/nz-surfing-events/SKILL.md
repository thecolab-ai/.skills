---
name: nz-surfing-events
description: "Look up competition dates, beaches, NZ series labels and postponements in Surfing New Zealand’s main season calendar, including overseas events. No surf forecasts, entry windows, heat times, rankings or live results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Surfing New Zealand"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://surfingnz.co.nz/events-page/event-enter-calendar/"
  thecolab.allowed_domains: "surfingnz.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Surfing NZ competition dates

Look up the main monthly [Surfing New Zealand calendar](https://surfingnz.co.nz/events-page/event-enter-calendar/).
Run from the repository root.

```bash
python3 skills/nz-surfing-events/scripts/cli.py --search Piha --json
python3 skills/nz-surfing-events/scripts/cli.py --on 2027-04-04 --search Raglan
python3 skills/nz-surfing-events/scripts/cli.py --on 2027-08-02
```

Search matches any part of the listing, including beach, event, series
or postponement text. Dates match the whole listed span, inclusive.
Omit filters for the monthly calendar, including past events, postponed
listings and overseas events. Use dates as printed. No time zone is given.

Always report postponements, the source update date and the permit and
date-change caveats. Preserve series numbers as published. An event window
does not establish which days will run. This excludes the separate series
recaps, undated entries outside the monthly list and LiveHeats registrations.

Include `event_url` where the monthly listing links to a Surfing NZ page.
Report `skipped_count` and `skipped_records` when present. The counts
cover verified listings. An unconfirmed match with skipped entries exits 6.

JSON has `results` and `meta` with season, published update date
(`latest_data`), UTC retrieval time, source URL and listed and returned
counts. Paging covers the one calendar page. Additional events may be
added. Invalid or unmatched filters exit 2, blocks 4, network failures 5
and unrecognised calendars 6. Flag calendars with only past dates. Treat errors as unknown.

© Surfing New Zealand. The [policies and documents](https://surfingnz.co.nz/policies-and-docs/)
page and calendar showed no open licence or commercial reuse grant. Link
to the source and verify permission before redistribution. See
[source notes](references/source-notes.md).
