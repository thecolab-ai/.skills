---
name: au-aflw-results
description: "Find Australian AFL Women's match results by season, club and round. Read home and away scores, goals, behinds and margins from AFLW Stats. Flags missing Grand Final listings. No men's AFL, live scores, ladders or fixtures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "AFLW Stats"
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
  thecolab.source_url: "https://aflwstats.com.au/matches"
  thecolab.allowed_domains: "aflwstats.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AFL Women's results

Read the [AFLW Stats season index](https://aflwstats.com.au/matches)
from this directory. The positional argument is a **season number**.
Omit both filters to list all published results. All commands support
`--json`.

    python3 scripts/cli.py 11 --round "Preliminary Finals"
    python3 scripts/cli.py 10 --club Kangaroos --round "Grand Final" --json
    python3 scripts/cli.py 1 --round "Round 7" --club Carlton --json

- Seasons 1–5 correspond to 2017–2021. Seasons 6 and 7 are separate
  2022 competitions. Seasons 8–11 correspond to 2023–2026.
- Match the exact club name or result badge nickname, such as
  North Melbourne or Kangaroos. Use the full round label in `meta.rounds`.
  Season 9 uses Week 1 rather than Round 1. Both filters ignore case.
- Report home and away teams, goals.behinds (points), result wording
  and match link. The dot separates two counts. Margins are points.
  A draw needs equal scores and a published draw label.
- Give the source URL, season, UTC retrieval time, `returned` and
  `total`. The season page has no match dates or update time.
  It may lag. Use the match links for details.
- `paging_complete` covers the one season page only. Show `partial`
  warnings, `skipped_count` and affected rounds and positions in
  `skipped`. If `grand_final_listed` is false, no verified Grand
  Final was found. Do not infer the reason or a champion. At verification
  this affected seasons 4 and 11.

Errors exit 2 for invalid input or no listed match, 4 blocked or rate
limited, 5 network failure and 6 changed or unverifiable data.

[AFLW Stats](https://aflwstats.com.au/) provides the data. No open licence
or reuse terms identified on the [matches](https://aflwstats.com.au/matches)
or [contact page](https://aflwstats.com.au/contact). Check permission
before redistribution or commercial use. See [source notes](references/source-notes.md).
