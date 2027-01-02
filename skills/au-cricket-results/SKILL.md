---
name: au-cricket-results
description: "Check Australia’s men’s and women’s international cricket results in Cricsheet by opponent, year, event and format. Get match dates, grounds, players of the match, margins, rain methods, draws and tie-breaks for Tests, ODIs and T20Is. Historical records only, no live scores, fixtures or domestic games."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cricsheet"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://cricsheet.org/downloads/"
  thecolab.allowed_domains: "cricsheet.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian international cricket results

Read the men's or women's Australian national team [Cricsheet archive](https://cricsheet.org/downloads/).

```bash
python3 skills/au-cricket-results/scripts/cli.py men --year 2026 --type test --opponent "New Zealand"
python3 skills/au-cricket-results/scripts/cli.py women --year 2022 --type t20i --opponent India --json
python3 skills/au-cricket-results/scripts/cli.py men --year 2023 --opponent India --type odi --event Final --json
python3 skills/au-cricket-results/scripts/cli.py women --limit 2 --offset 2 --json
```

- Choose `men` or `women`. Optional filters use the first match day’s calendar
  year, full case-insensitive opponent name (or NZ) and `test`, `odi`,
  `t20i` or `t20`. Newest starts first. Each call downloads one ZIP.
  Follow `next_offset` with the same filters and `--limit` (1–100, default 20).
- `--event` matches part of an event name or sub-name, or an exact stage
  such as Final. Check the event and stage together. Games missing event
  details cannot match that filter. Preserve all published names in
  `player_of_match`. Null event or award means unknown.
- Give the ID, listed calendar days, teams in source order, format, ground
  and entire outcome. Dates have no times or offsets. A null ground is unknown.
  Keep innings with runs, wickets, rain method and any tie eliminator.
  A tie can have an eliminator winner. Preserve draws and no results.
- Cite the ZIP URL, UTC retrieval time and latest verified match day across
  that archive. Report total matches for the filters, returned count, skips,
  withheld count if stated and whether paging finished. Withheld counts are
  archive-wide. The [withholding policy](https://cricsheet.org/withheld-matches)
  affects the men's archive. Absence or a null count cannot establish that
  no games occurred. Coverage can lag and this is historical data only.

Credit Cricsheet. Match extracts and fixtures use the
[Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).
Preserve notices and identify the licence on reuse. MIT covers the code.
See [source notes](references/source-notes.md).
