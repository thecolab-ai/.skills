---
name: au-sydney-hobart
description: "Australian sailing results for the 2024 and 2025 Rolex Sydney Hobart Yacht Race. Look up a yacht’s final IRC handicap or Line Honours place, race time, division, retirement and jury notes. Excludes tracking, live positions and other years."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,tas"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cruising Yacht Club of Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://feeds.cycaracing.com/v2/races/185"
  thecolab.allowed_domains: "feeds.cycaracing.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rolex Sydney Hobart Yacht Race

Use the Cruising Yacht Club of Australia (CYCA) final tables for either completed edition.

```sh
python3 scripts/cli.py 2025 irc --yacht river
python3 scripts/cli.py 2025 line --yacht comanche --json
python3 scripts/cli.py 2024 irc --yacht Wings
python3 scripts/cli.py 2024 line --yacht lawconnect
```

Choose 2024 or 2025 and either `irc` for overall handicap places plus IRC divisions or `line` for Line Honours. Omit `--yacht` for the whole category. A case-insensitive name fragment can match several yachts. Each table includes retirees, whose place and time are null. The same yacht may appear in both tables.

Report the year, category, source place, time type, duration (days, hours, minutes, seconds), flags and footnote together. Preserve ties. An IRC corrected time cannot tell you when the boat crossed the line. Do not apply penalties or redress again. The feed covers final standings only. There are no tracking positions, projections or 2026 results here.

JSON includes the full category count, finishers, rows returned, the results URL, Sydney start (AEDT, UTC+11), race end in UTC (`latest_data`) and UTC retrieval time. The end timestamp is the final feed clock. Revision date unknown. A missing match, unpublished race or incomplete response is an error.

[CYCA results](https://rolexsydneyhobart.com/race/2025/results) and [public feed](https://feeds.cycaracing.com/v2/races/185). No open licence or commercial reuse grant found. Check permission with CYCA before redistribution or commercial use. MIT covers the code.

See [source notes](references/source-notes.md) for feed fields and coverage checks.
