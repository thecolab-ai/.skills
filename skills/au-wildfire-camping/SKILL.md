---
name: au-wildfire-camping
description: "Browse camping gear at Wildfire Sports and Trek Australia. Check tent, sleeping bag and mat specifications, packed sizes, weights and single-product AUD offers. No recommendations, shipping or local stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Wildfire Sports & Trek"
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
  thecolab.source_url: "https://www.wildfiresports.com.au/gear/camping/"
  thecolab.allowed_domains: "www.wildfiresports.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wildfire Sports & Trek camping gear

Use this Australian retailer's category pages to find an exact handle, then check
the same page with `--item`. Keep the tilde and number when present.

```bash
python3 scripts/cli.py tents
python3 scripts/cli.py tents --item msr-hubba-hubba-lt-2-person-tent-sandstone --json
python3 scripts/cli.py bags --page 3 --item sea-to-summit-spark-1c-down-sleeping-bag-regular
python3 scripts/cli.py mats --page 2 --item sea-to-summit-ether-light-xr-pro-air-sprung-cell-i~81551226 --json
```

- `tents` includes hammocks, `bags` includes blankets and `mats` covers sleeping mats.
  Results cover one page of up to 24, including sold-out products. Check `page`,
  `pages`, `page_size`, `total` and `returned`. Multiple pages mean `partial: true`
  even on the last page. Listings can move. Long titles can be clipped
  when a card has no full title.
- `from_price_aud` is the category card’s advertised starting price, including
  on sold-out and grouped cards. It can be null. Use the item’s `offer`
  for a checked single-product price and availability.
- Unreadable or duplicate cards count towards `page_size`. Report `skipped_count`
  and `skipped` (handles or card positions). Any skips make the listing partial
  even when paging is complete. If the requested item could be among the skips,
  its details are unknown (exit 6). A populated page with no readable cards also fails.
- Item details use the full title. Preserve the reported units and repeated
  specification labels. Packed weight and minimum weight can differ. Missing
  fields are unknown. Do not infer ratings or give suitability advice.
- `sold_out_badge` describes the card only. A single-product `offer` gives
  the page price in AUD, online availability and the retailer's validity date.
  For grouped variants `offer` is null. Specs refer to the initial selection only.
  No store stock, cart, shipping or forecasts. Update time unknown. Cite the
  URLs and UTC retrieval times in `meta` and, for details, `meta.listing`.
- Exit 2 for invalid input, a page past the last page or an absent item,
  3 for missing Brisbane time data,
  4 for blocks or rate limits, 5 for unavailable sources, 6 for changed pages,
  inconsistent data or expired offers. Refetch the listing if a product moves.
  Wildfire can rate-limit cloud servers. Use a home connection and respect
  any retry interval.

[Terms of use](https://www.wildfiresports.com.au/terms_of_use) prohibit
reproduction except as allowed by the copyright notice. No open licence or
commercial reuse permission identified. Check permission before reuse.
See [source notes](references/source-notes.md).

Wildfire’s robots.txt asks for at least one second between requests, including separate runs.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
