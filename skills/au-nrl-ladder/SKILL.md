---
name: au-nrl-ladder
description: "Check Australian NRL and NRLW ladder positions, wins, byes, competition points, points differential, home and away records, form and streak for a season and round. No finals results, fixtures or live scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "National Rugby League"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.nrl.com/ladder/"
  thecolab.allowed_domains: "www.nrl.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NRL and NRLW regular season ladders

Run from the skill folder. Specify a competition, year and regular season round.

```bash
python3 scripts/cli.py nrl --season 2026 --round 27 --team Warriors
python3 scripts/cli.py nrlw --season 2026 --round 11 --json
```

- Omit `--team` for the whole published ladder. Use an exact nickname
  or full name such as “New Zealand Warriors” for one club. “NZ Warriors”
  also works. Each response reads one unpaged ladder.
  Report the position in the full list and the number of clubs listed.
- `points` means competition points. Points for, against and difference
  refer to match scoring. Played excludes byes. Keep the published order
  even for equal competition points.
- Keep home and away records, form and streak as published. Missing values
  are unknown. Form and streak can cover more games than the current season.
  Mention any clubs in `meta.skipped_rows`. Ranks retain their original positions.
- Give the season and round with the URL and UTC retrieval time.
  The source publishes no update timestamp or guarantee the round is
  over. Tables can change during play. Preserve partial coverage warnings.
  Unknown clubs, substituted seasons or rounds, and populated tables with no games
  played give errors. Avoid inferring current form from an old round.

© National Rugby League. The [NRL Network terms](https://www.nrl.com/terms-of-use/)
limit use to private, non-commercial purposes. Reproduction and publication
require prior written consent except as permitted by copyright law.
No schedule, logos, odds or match commentary are included.

See [source notes](references/source-notes.md) for checks and limitations.

An empty positions array is unverified and exits 6. Standings remain unknown.
