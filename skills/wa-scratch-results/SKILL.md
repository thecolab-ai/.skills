---
name: wa-scratch-results
description: "Look up Western Australian Scratch’n’Win instant lottery games, published odds by prize level and top prize claims from Lotterywest. Includes ended games. No remaining odds, ticket checking, buying or predictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Lotterywest"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.lotterywest.wa.gov.au/games/scratch-n-win"
  thecolab.allowed_domains: "www.lotterywest.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA Scratch’n’Win results and odds

List the [Lotterywest catalogue](https://www.lotterywest.wa.gov.au/games/scratch-n-win)
from this folder. Then select one exact `game` slug for its published
results and odds. Titles may recur. Check the game number.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --game hit-2000
```

- Report the claim and end notices together, including any expiry date.
  No notice of an end date does not establish that the game is on sale.
  Missing claim data is unknown. A claim count is neither a remaining
  prize count nor an indication of what is available to win.
- Keep prize levels, counts, pools and odds as printed. Amounts are AUD.
  Check `overall_odds_format_unclear` for the game and
  `odds_format_unclear` for each prize level. Never supply a missing
  “1 in” prefix.
  Lotterywest says odds are rounded. Overall odds cover the entire
  game distributed across WA. No current odds, advice, ticket validation
  or purchase workflow.
- Cite Lotterywest, the URL and UTC retrieval time. `listing_updated`
  is the catalogue entry revision in UTC. The claim figures have no
  known update time and may lag. Calendar dates refer to Western
  Australia (Australia/Perth).
- Report the catalogue total and returned count, plus any partial flag
  and named skips. `prize_rows` counts printed levels before skips,
  excluding a completely blank trailing row.
  Exit 2 means invalid input or no match, 4 blocked or limited, 5 network
  failure and 6 unverifiable source.

[Lotterywest](https://www.lotterywest.wa.gov.au/legal/governance-and-legal-information)
states copyright Lotterywest, all rights reserved. No open licence
identified. Credit Lotterywest and check permission before republication
or commercial use. See [source notes](references/source-notes.md).
