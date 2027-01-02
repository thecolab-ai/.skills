---
name: nz-super-smash
description: "Look up New Zealand Cricket’s published 2026–27 Super Smash schedule by round, team, date or venue. Includes NZ start times and finals placeholders. No live changes, scores, ticketing or confirmed finalists."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "New Zealand Cricket"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzc.nz/super-smash-back-to-where-it-began/"
  thecolab.allowed_domains: "www.nzc.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Super Smash 2026–27 fixtures

Read the schedule PDF linked from [NZC's announcement](https://www.nzc.nz/super-smash-back-to-where-it-began/).
Run from the repository root.

```bash
python3 skills/nz-super-smash/scripts/cli.py --round 10
python3 skills/nz-super-smash/scripts/cli.py --venue Auckland --round grand --json
python3 skills/nz-super-smash/scripts/cli.py --on 2026-12-27 --team Sparks --json
python3 skills/nz-super-smash/scripts/cli.py --on 2027-01-25
```

Omit filters for the full announcement schedule. Use rounds 1 through
10, `elim` or `grand`. Search either printed team name or part of a
ground or town, ignoring case and macrons. Northern Brave (W) and
Northern Brave (M) are separate sides. Keep the printed finals
placeholders. No later changes, standings, tickets or broadcast details.

**Include the schedule conflict.** The article describes ten match days
and a Kings–Brave rematch on 21 January. The PDF lists that match on
24 January and two Wellington fixtures on 25 January. Quote the PDF
as a published schedule. The current dates remain unconfirmed.

Use `start_nz` for start time and date in Pacific/Auckland. Include the
PDF URL, modification time (`meta.latest_data`), UTC retrieval time and
warning. JSON includes listed and returned match counts. A historical
season is flagged. Invalid or unmatched filters exit 2, access and network
failures 4 or 5, and changed or incomplete schedules 6.

© New Zealand Cricket. No open reuse licence found. Attribute NZC and
link to the original. The [Cricket Central terms](https://www.nzc.nz/corporate/cricket-central-terms-of-use/)
reserve rights for that app and associated services, restricting copying
and extraction to legally permitted uses or prior written consent.
See [source notes](references/source-notes.md).
