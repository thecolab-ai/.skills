---
name: newcastle-theatre
description: "Find shows on the Civic Theatre Newcastle calendar in New South Wales, Australia, including Playhouse and Newcastle City Hall listings. Look up dates, venues and genres by month or title. Excludes booking, individual session times and live ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "events"
  thecolab.source_owner: "City of Newcastle"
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
  thecolab.source_url: "https://civictheatrenewcastle.com.au/whats-on"
  thecolab.allowed_domains: "civictheatrenewcastle.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Newcastle theatre calendar

Read the City of Newcastle’s [What’s on calendar](https://civictheatrenewcastle.com.au/whats-on) for Civic Theatre, Playhouse and City Hall listings in NSW.

```bash
python3 skills/newcastle-theatre/scripts/cli.py --month 2027-01
python3 skills/newcastle-theatre/scripts/cli.py --venue "City Hall" --json
python3 skills/newcastle-theatre/scripts/cli.py --title "Dinosaur" --json
```

- Omit filters to list all shows in the expanded calendar. Title and venue use case-insensitive substrings. “Civic Theatre” also matches “Playhouse, Civic Theatre”. All supplied filters must match.
- Use YYYY-MM for any month overlapping a published date or range. Choose a month still listed. Dates are Newcastle calendar dates (Australia/Sydney). A range can have days without performances.
- Give the title, venue, category, printed dates, any listing flag and show URL. A missing flag gives no availability information. Even a displayed flag may be outdated. Excludes individual sessions, prices, seat checks and sales.
- Include the matching and listed counts, calendar URL and UTC retrieval time. The site gives neither an independent total nor a last update. Only this calendar is covered.
- A calendar that shows its own “No shows match your filters.” notice exits 0 with no results. Future shows are then unknown. Bad filters, or filters matching nothing in a listed calendar, exit 2. Blocked requests or outages exit 4 or 5. Unsupported or incomplete listings exit 6. See [source notes](references/source-notes.md).

© City of Newcastle. The [disclaimer](https://civictheatrenewcastle.com.au/disclaimer) warns that circumstances may change after publication. The [terms](https://civictheatrenewcastle.com.au/terms-conditions) concern tickets and venue use. No open licence for listings was found. Check permission for republication or commercial use. MIT applies to the code.
