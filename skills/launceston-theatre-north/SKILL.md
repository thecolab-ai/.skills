---
name: launceston-theatre-north
description: "Find shows, venues, performance dates and listed ticket price categories from Theatre North in Launceston, Tasmania. No seat availability, purchase or booking actions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "launceston"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Theatre North"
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
  thecolab.source_url: "https://theatrenorth.com.au/whats-on"
  thecolab.allowed_domains: "theatrenorth.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Theatre North programme and prices

Read [What’s On](https://theatrenorth.com.au/whats-on) for public event
names, categories, venues, dates and links. Omit filters for the full listing.
Filter by `--date YYYY-MM-DD` or give `--show` a programme ID or unique full
title for prices, fee notices, advertised running time and show notes.
Combine filters to narrow results.
Shows and dates change, so refresh IDs from the programme as needed.

```sh
python3 scripts/cli.py --date 2027-05-23
python3 scripts/cli.py --show amtf-godspell-27 --json
python3 scripts/cli.py --show tasmanian-fibre-festival-27
python3 scripts/cli.py --show "Toni Childs" --json
```

All dates for matching shows are retained in Australia/Hobart local time.
Programme dates are distinct days. Session times are unknown. Retain price
ranges, qualifiers and fee notices (AUD assumed). Null notices mean fees are unknown.
Keep `listed_prices` (summary) with `additional_price_lists` and `price_warning`.
Keep `early_bird_notices` with the prices. Null means no early bird notice
was found. Do not infer missing years or whether a sale is still open.
Detailed prices may fall outside the summary range. Do not infer a maximum.
No seat map, availability, ticket purchase or final cost.

JSON includes the source URL, programme URL, UTC retrieval time, show counts
and paging completion. Report any `skipped` shows and `skipped_prices` with
their counts. `latest_data` is the last date across verified shows.
Revision date unknown. Exit 2 for invalid input or no match, 4 blocked
or rate limited, 5 network failure, 6 changed or unverifiable data.

© Theatre North Inc. Its [disclaimer](https://theatrenorth.com.au/disclaimer)
provides no accuracy or completeness guarantee. [Terms](https://theatrenorth.com.au/terms-conditions)
cover ticketing and attendance. No open licence identified. See [source notes](references/source-notes.md).

An index without verified shows or a filter miss on a partial programme exits 6.
