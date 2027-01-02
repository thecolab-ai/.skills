---
name: au-afl-results
description: "Look up men's Australian Football League scores on AFL Tables by season, club, date or finals, with goals, behinds, venues and attendance. Excludes AFLW, fixtures and live scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "AFL Tables"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://afltables.com/afl/seas/season_idx.html"
  thecolab.allowed_domains: "afltables.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AFL men's match results

Use a home connection. This site can time out from cloud servers.
Run from the skill folder.

```bash
python3 scripts/cli.py 2026 --date 2026-09-26
python3 scripts/cli.py 2025 --team "Brisbane Lions" --finals --json
```

- Select an AFL season from 1990 through the current year. Optional filters
  are team name, local date, and either `--finals` for
  all finals stages or `--tables-round` using the archive's numbering.
  Use the listed club name or GWS for Greater Western Sydney. Brisbane
  selects the Bears or Lions when the season identifies just one of them.
  Matching ignores case, accents, quotes and dash styles. Omit filters for the full page.
- **Round numbers differ from the league's.** AFL Tables counts Opening
  Round as Round 1 from 2024 and shifts later numbers. Use a date when
  matching external results. Keep the source stage label.
- Scores read goals.behinds (total points) in source order. The archive's
  `quarter_scores` are cumulative through each quarter. Keep any
  `extra_time_scores` separate and use the published `result_label` for draws and margins.
  Attendance counts people. A blank means unknown. Dates are local to the venue. The site's
  [notes](https://afltables.com/afl/notes.html) warn of time errors, so
  kick-off times are omitted.
- Report the matching and listed counts, latest verified game date,
  source URL and UTC retrieval time. If `partial`, give `skipped_count` and
  the stage and page position in `skipped`. The unpaged archive can lag or
  omit games. A missing result leaves the outcome unknown. There is no
  published update time.

Credit [AFL Tables](https://afltables.com/afl/seas/season_idx.html), an
independent historical archive. No reuse licence or commercial permission
was found on the season pages or index. Confirm permission before republication.

See [source notes](references/source-notes.md) for parsing and checks.

AFL Tables returned HTTP 404 for robots.txt, so no crawler rules were available.
