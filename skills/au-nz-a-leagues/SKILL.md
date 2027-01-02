---
name: au-nz-a-leagues
description: "Check Australia and New Zealand football standings for A-League Men and A-League Women in 2026/27. Read Wellington Phoenix, Auckland FC or Australian club positions, points, goal difference and records. No live match updates, forecasts or fixtures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Australian Professional Leagues Company Pty Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://aleagues.com.au/ladders/"
  thecolab.allowed_domains: "aleagues.com.au,match.api.aleagues.football"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# A-Leagues standings

Run from the skill folder. Select `men` or `women`. Omit `--club` for the
whole ladder. The club filter matches a case-insensitive substring of the
official name or an exact team code.

```bash
python3 scripts/cli.py men --club "Wellington Phoenix"
python3 scripts/cli.py women --club WEL --json
python3 scripts/cli.py men --club "Auckland FC" --json
```

- Report the competition, published position, club and points. P, W, D
  and L count matches played, won, drawn and lost. GF, GA and GD are
  goals for, goals against and goal difference. Points come from the league.
- Cite the [ladder](https://aleagues.com.au/ladders/), feed URL and UTC
  retrieval time. The only data period is the 2026/27 season. The source
  gives no standings timestamp or guarantee about in-progress matches.
  This skill stops if that season ceases to be marked current.
- Personal, non-commercial use only. Preserve **© 2026 Australian Professional
  Leagues Company Pty Ltd ACN 646 799 199** and other proprietary notices.
  The [terms](https://aleagues.com.au/terms-and-conditions/) allow a small
  number of personal copies and restrict modification and distribution.
  The [feed robots file](https://match.api.aleagues.football/robots.txt)
  signals reference use and no AI training. For listed crawlers including
  GPTBot, robots.txt disallows automated access to this path. Check that
  your use is allowed.

See `references/source-notes.md` for coverage. `scripts/provenance.py`
supplies the JSON envelope. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks both feeds.
