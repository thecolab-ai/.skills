---
name: auckland-fix4u
description: "Look up dated FIX4U Auckland, New Zealand phone and tablet repair prices by model for iPhone, Samsung Galaxy, iPad, Huawei, OPPO, LG and Surface. Includes screen options, battery or charging prices where listed. No diagnosis, stock or final quote."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "FIX4U"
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
  thecolab.source_url: "https://fix4u.co.nz/repair-prices/"
  thecolab.allowed_domains: "fix4u.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# FIX4U Rosedale

Read one of FIX4U's [Auckland repair price lists](https://fix4u.co.nz/repair-prices/)
from this directory.

```sh
python3 scripts/cli.py iphone-screen "13 mini"
python3 scripts/cli.py samsung-screen "s23 ultra" --json
python3 scripts/cli.py ipad A2602
python3 scripts/cli.py other "surface go"
```

- Use `iphone-screen`, `iphone-battery`, `samsung-screen`,
  `samsung-battery`, `ipad`, or `other` (Huawei, OPPO, LG and Microsoft
  Surface). The second argument matches a case-insensitive substring in
  the displayed model label. Compact names, + for Plus, manufacturer prefixes
  such as Samsung and individual names in grouped rows also work. For example,
  `iphone-battery "iPhone 12 Pro"` can return both a shared row and the Pro Max.
  Check the full model before quoting.
  Totals count rows on the selected page, including grouped models.
- Preserve the full label and column titles. An unlisted price is null.
  iPhone screens are third-party parts. Keep Samsung OEM, OLED and LCD
  separate. The iPad Glass / touch column is separate from LCD. Surface
  Go charging figures refer to a charging issue, with the work unspecified.
- Cite NZD including GST, price list month, source link and UTC retrieval
  time. The lists may have different dates. Prices are indicative. Final
  quotes and parts availability depend on the shop and inspection.
- Report `partial`, `skipped_count` and `skipped` for unreadable models.
  A miss on a partial list exits 6. The warranty note reflects the price
  page and does not establish coverage for a particular repair.
- Bad input or no match on a complete list exits 2, blocked access 4, network failure 5 and
  an unverifiable list 6. Reject future months and flag lists 12 months old
  or older using Pacific/Auckland time.

## Terms

[FIX4U](https://fix4u.co.nz/terms-conditions/) reserves all rights. Its
terms cover assessment and agreement on work, pricing and warranty. No open
licence or commercial reuse grant identified. Check permission for reuse.
MIT covers the code. See [source notes](references/source-notes.md).
