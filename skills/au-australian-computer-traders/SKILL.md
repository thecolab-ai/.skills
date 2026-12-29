---
name: au-australian-computer-traders
description: "Browse Australian Computer Traders refurbished laptop prices, condition grades, configurations and SKUs by brand or budget category and page. Personal use only. No live stock or checkout checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Australian Computer Traders"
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
  thecolab.source_url: "https://www.australiancomputertraders.com.au/"
  thecolab.allowed_domains: "www.australiancomputertraders.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Computer Traders refurbished laptops

For personal non-commercial use. Choose a laptop category at [Australian Computer Traders](https://www.australiancomputertraders.com.au/laptop-computers/). Supported categories are `acer`, `apple`, `asus`, `dell`, `hp`, `lenovo`, `microsoft`, `under500` and `under1000`. The last two are site categories. Quote each actual price. Quoted labels such as `"Dell Laptops"` and `'Under $500'` also work.

```bash
python3 skills/au-australian-computer-traders/scripts/cli.py apple
python3 skills/au-australian-computer-traders/scripts/cli.py dell --page 2 --json
python3 skills/au-australian-computer-traders/scripts/cli.py under500
```

Return the listing title and SKU together, including the condition grade on the card. Include `was` only when shown. The `specifications` array keeps the listing bullets in order, including graphics when shown. Flag partial pages and report skipped rows by SKU, title or position. Prices use AUD as shown in card data, assumed from the Australian storefront when unstated. No delivery, live stock, device inspection or checkout check.

One page per request. Allow at least one second between requests. Cite the source URL, UTC retrieval time, page and its reported product total. The listing has no verified effective date (`latest_data` is null). Follow `next_page` until `paging_finished` for that category. Pages can reflect different snapshots, even in one session. Entries may move or repeat. Do not combine counts across pages or claim a complete current inventory.

Empty categories exit 0. Exit 2 for invalid category or page, 404 or a page past the end, 4 for blocks or rate limits, 5 for fetch failures and 6 for unverifiable or inconsistent listings.

If the page only supplies hidden JavaScript fallback cards, exit 6: their prices are not verified. Open the category in a browser to check the displayed listings instead.

The [website terms](https://www.australiancomputertraders.com.au/website-terms-of-use/) allow limited display, downloading or printing for personal non-commercial use or to purchase products, subject to restrictions. Other uses require permission. Retain all notices. [Robots rules](https://www.australiancomputertraders.com.au/robots.txt) specify a one-second crawl delay and disallow rf queries. This skill uses category paths and pgnum only.
See [source notes](references/source-notes.md).
