---
name: au-lotto-results
description: "Look up recent Australian lottery results from Lotterywest, including Powerball, OZ Lotto, Saturday Lotto, Millionaire Medley, Set for Life, Cash 3 and Super66. Returns draw dates, numbers, division prizes and WA winner counts. No ticket checking, predictions, purchases or full archive."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Lotterywest"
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
  thecolab.source_url: "https://www.lotterywest.wa.gov.au/results"
  thecolab.allowed_domains: "www.lotterywest.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian lotto draw results

Read the recent results window for one game from
[Lotterywest](https://www.lotterywest.wa.gov.au/results). From this folder run

```sh
python3 scripts/cli.py --game powerball --json
python3 scripts/cli.py --game cash-3
```

- Choose `powerball`, `cash-3`, `super66`, `saturday-lotto`, `oz-lotto`,
  `set-for-life` or `millionaire-medley`. Add `--draw NUMBER` for one
  draw number in that game's window. Draw numbers can repeat across games.
  No historical archive, ticket checking, forecasts or purchasing.
- Keep the order, leading zeroes and repeated digits. The Powerball is
  separate from the main numbers. Keep supplementary numbers separate too.
- Division keys are published division numbers. Report the feed's `each`
  and `pool` in AUD, `winners` as total winners and `wa` as WA winners.
  For [Set for Life](https://www.lotterywest.wa.gov.au/games/set-for-life)
  the top two prizes involve instalments. Never describe these amounts as
  immediate cash payouts or infer payments from a prize pool.
- Cite Lotterywest, `results_url`, game, draw number, draw date (WA calendar,
  Australia/Perth, UTC+08:00), and UTC retrieval time. Include warnings and report
  skipped entries. The source gives no update time. Results may lag.
  `latest_data` is the newest readable date in the game's window before
  filtering. Never infer the latest completed draw from partial data.
- `total` covers the single feed window for this game. `returned` counts
  filtered readable draws. Exit 2 means invalid input or no match in the
  window, 4 blocked or limited, 5 network failure and 6 unverifiable data.

[Lotterywest](https://www.lotterywest.wa.gov.au/legal/governance-and-legal-information)
states copyright Lotterywest, all rights reserved. No open reuse licence
identified. Credit Lotterywest and check permission before republication
or commercial use. See [source notes](references/source-notes.md).
