---
name: brisbane-council-events
description: "Search Brisbane City Council events in Queensland, Australia by date, venue or title. Read session times, listed prices, age information and booking notices for libraries, shows, fitness and other activities. Limited to the daily event feed, without live ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Brisbane City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/brisbane-city-council-events/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane City Council events

Look up listings from Council's What's on in Brisbane calendar, including
library sessions, fitness activities, performances and exhibitions.

```bash
python3 skills/brisbane-council-events/scripts/cli.py search --venue Planetarium --limit 1
python3 skills/brisbane-council-events/scripts/cli.py search --on today --limit 5 --json
python3 skills/brisbane-council-events/scripts/cli.py search parkrun --limit 2 --json
```

Combine a partial title, `--venue` (venue, location, address or suburb text)
and `--on` (today or YYYY-MM-DD). Use at least one. Text matching ignores
case. Dates are local to Brisbane, Queensland (AEST, UTC+10 year-round).
A day includes earlier sessions and events spanning that date. It does
not establish opening hours. Use `schedule` for the published wording.
Date-only entries have null local times. Results sort by start date and
time. `--limit` defaults to 10 (1–2000).

**Always report partial coverage.** Council updates this extract daily
and caps it at 2,000 events. The last day can be incomplete. Give
`meta.latest_data` (snapshot date), `retrieved_at` and `latest_start_date`.
Check `matched`, `returned` and `truncated` for the local filter and limit.
A missing event could fall outside this extract.

Preserve each title, URL, `event_status`, `bookings_required`, age and
price text (AUD). Booked-out and cancelled listings can appear. Nulls mean
unknown. Check the linked listing for changes and booking details. Never
infer ticket availability. The skill makes no bookings.

[Events dataset](https://data.brisbane.qld.gov.au/explore/dataset/brisbane-city-council-events/)
© Brisbane City Council, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Council and indicate changes. The [portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automatic access. robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md) for parsing and verification.
