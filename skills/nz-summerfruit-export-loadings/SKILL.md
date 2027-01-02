---
name: nz-summerfruit-export-loadings
description: "New Zealand cherry, apricot, nectarine, peach and plum export loadings in kilograms from Summerfruit NZ: how much was loaded this week, season to date, how that compares with last season, and which countries or regions it went to (Taiwan, China, Vietnam, Pacific and others). Current season and any earlier season the industry body still links. Use for questions about cherry exports, stonefruit or summerfruit shipments and export destinations. Not total harvest or production, orchard prices, returns, forecasts or other fruit, and not customs trade value (use nz-overseas-trade)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "farming"
  thecolab.source_owner: "Summerfruit New Zealand"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "6h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.summerfruitnz.co.nz/industry/market-data"
  thecolab.allowed_domains: "www.summerfruitnz.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Summerfruit NZ export loadings

Kilograms of cherries, apricots, nectarines, peaches and plums loaded for export, from the
[Summerfruit NZ market data page](https://www.summerfruitnz.co.nz/industry/market-data).
Updated weekly during the export season (about November to April).

```bash
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py loadings --json
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py loadings --fruit cherries
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py destinations --fruit cherries --json
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py destinations --destination Taiwan --json
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py loadings --season 2025-26 --json
python3 skills/nz-summerfruit-export-loadings/scripts/cli.py seasons --json
```

- `loadings`: this week, season to date, the same point last season and the published change.
- `destinations`: **season to date** by destination. There is no weekly figure by destination.
  Blank destinations are hidden and counted unless you pass `--all` or name one.
- `seasons`: the seasons the site links. Usually the current one and the one before.

## Reading the answer

- Always give the week ending or as-at date, and say "loaded for export", not harvested or sold.
- `null` is a blank cell in the source. It gives no reason. `0` is a published zero.
- Destinations are named by the source and include groups such as "Pacific", "Asia (other)" and
  "Others". A country that is not listed may be inside a group: say it is not listed, not that it took none.
- `warnings` says when the source's own rows and totals disagree. Report the published total and the
  warning. Do not correct it.
- `partial` is true when a figure could not be read. `skipped` counts them.

## Terms

© Summerfruit NZ, all rights reserved ([site](https://www.summerfruitnz.co.nz/)). No open licence and
no written ban on automated reading was found, and there is no robots.txt. Credit Summerfruit New
Zealand, quote the figures you need and link the page rather than republishing whole tables.

Layout, traps and tests: `references/source-notes.md`. Code: `scripts/cli.py`.
