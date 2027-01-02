---
name: au-auspc-market
description: "Check Australian AusPC Market cable prices including GST by category page, SKU, listed stock count and data sheet length or colour from a product link. No shipping estimate or compatibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "AusPC Market"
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
  thecolab.source_url: "https://www.auspcmarket.com.au/"
  thecolab.allowed_domains: "www.auspcmarket.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AusPC Market Australia

Use an Australian category path or copy a product URL from the category
results. Omit query parameters. This site can refuse cloud connections
with HTTP 403. Run it from a home connection if blocked.

```bash
python3 skills/au-auspc-market/scripts/cli.py 4525-hdmi-21-cable-8kx4k
python3 skills/au-auspc-market/scripts/cli.py 4552-cat6-utp-patch-cable --page 2 --json
python3 skills/au-auspc-market/scripts/cli.py https://www.auspcmarket.com.au/hdmi-21-cable-8kx4k/608543-1mhdmi2-1highgradecable8k-60hz-4k-120hz.html
python3 skills/au-auspc-market/scripts/cli.py cat6-utp-patch-cable/607232-0-25mgreycat6utpcable.html --json
```

One page per request. Category results include SKU, name, GST-inclusive
AUD price and product link. Meta includes page, range, returned count,
total and next_page. Follow next_page until paging_complete. The final
page is still partial if earlier pages exist. Later pages identify the
category by its URL path. Results may change between calls.

A product lookup also checks the structured offer and reports its
availability label and listed item counter. The data_sheet field includes
distinct rows from data sheets and specific references in page order.
Keep length units as printed. A null count means unknown. A round number
such as 100 may be a display limit. Do not infer physical inventory,
delivery, trade pricing or suitability. No listing update date is given.
Price validity dates are checked against the UTC date because the store
does not state a time zone. JSON meta gives source URL and UTC retrieval.

Exit 2 invalid path or 404, 4 blocked, 5 network failure, 6 changed,
incomplete, expired or unsupported result.

[Terms](https://www.auspcmarket.com.au/content/6-terms) state prices
include Australian GST, can change and stock indicators can lag sales.
No open licence identified. Check permission for redistribution.
See [source notes](references/source-notes.md).

AusPC Market’s robots.txt restricts named crawlers, search and filter URLs. These lookups use public category and product paths.
