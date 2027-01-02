---
name: fremantle-markets
description: "Find Fremantle Markets traders, stall numbers, Hall and Yard hours and public holiday trading notices in Western Australia. Excludes contact details, stock, stall availability and individual attendance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "fremantle"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Fremantle Markets"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://fremantlemarkets.com.au/meet-our-traders"
  thecolab.allowed_domains: "fremantlemarkets.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fremantle Markets

Read [trader locations](https://fremantlemarkets.com.au/meet-our-traders)
or [trading notices](https://fremantlemarkets.com.au/trading-days-%26-hours).
Requires Python 3.10+ and the standard library.

```bash
python3 skills/fremantle-markets/scripts/cli.py traders --name Coffee
python3 skills/fremantle-markets/scripts/cli.py traders --stall Y2 --json
python3 skills/fremantle-markets/scripts/cli.py traders --area yard --page 2 --json
python3 skills/fremantle-markets/scripts/cli.py hours
```

- `traders` accepts a case-insensitive name fragment and optional area
  (`yard`, `hall`, `lane` or `"Market Lane"`). Use `--stall` for one exact code
  within a listing, e.g. Y2 also finds “Y1 & Y2”. Keep the full label as printed.
  Stalls can be shared or grouped. Follow `meta.next_page` until null
  for all matches, 25 traders per page. Contact details are excluded.
- `hours` returns the regular market days, separate Yard and Hall hours
  and all published holiday and extra trading sections. Preserve each
  year's heading and pending notices. A holiday marked open may omit
  times. No inference about unlisted dates or individual attendance.
- Add `--json` to either command. Times are local to Western Australia
  (AWST, UTC+8). Report the source page, sitemap date and UTC retrieval
  time. The sitemap date does not verify each trader or notice.
- Report `meta.skipped_count` and `meta.skipped` for partial results.
  An empty selection on a partial directory exits 6. Treat skipped entries as unknown.
- An empty directory is unverifiable and exits 6. Invalid input, a filter miss on a populated list or a page past the end exits 2, access blocks 4, network
  errors 5 and changed or incomplete pages 6.

## Rights

© Fremantle Markets. Both pages state all rights reserved. See also the
[privacy policy](https://fremantlemarkets.com.au/privacy-policy).
No open licence found. Confirm permission for redistribution or commercial
reuse. MIT covers the code. See [source notes](references/source-notes.md).
