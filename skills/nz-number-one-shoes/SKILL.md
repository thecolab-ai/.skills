---
name: nz-number-one-shoes
description: "Search Number One Shoes and Hannahs in New Zealand for school shoes, sandals, boots and other footwear. Read listed NZD prices by colour and named promotions. No size availability, store stock or checkout quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Number One Shoes & Hannahs"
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
  thecolab.source_url: "https://www.numberoneshoesandhannahs.co.nz/"
  thecolab.allowed_domains: "www.numberoneshoesandhannahs.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Number One Shoes & Hannahs NZ

Search the [NZ storefront](https://www.numberoneshoesandhannahs.co.nz/)
from the skill folder. This site refuses cloud connections. Run from a
New Zealand home connection.

```sh
python3 scripts/cli.py Vox
python3 scripts/cli.py school --page 2 --json
```

- Search for a style or keywords. Some brand names redirect to a category.
  Add another word to narrow the search. Rankings may change between calls.
- Each listing is a style and colour. Preserve its title, NZD price, link
  and named promotion if supplied. No discount calculations. A missing
  promotion is unknown. The search price cannot confirm stock, available
  sizes, checkout totals or eligibility.
- Quote `sale_end` as printed, without assuming a time zone. Flag past
  dates. It is not a price update timestamp. Include the search URL and
  UTC retrieval time. No source update time is published.
- Use `next_page` until null. `paging_complete` is true only when the
  entire result set fits in the response. Empty searches, invalid pages
  and category redirects exit 2. Access refusals exit 4, network failures
  5 and changed or inconsistent data 6.

[robots.txt](https://www.numberoneshoesandhannahs.co.nz/robots.txt)
disallows automated access to this path. Check that your use is allowed.
See the retailer's [promotion terms](https://www.numberoneshoesandhannahs.co.nz/promotion-tcs)
and [sign-up conditions](https://www.numberoneshoesandhannahs.co.nz/terms-conditions-customer-sign-up).
No open licence or commercial reuse grant identified. Attribute Number One
Shoes & Hannahs and link to the listing. MIT covers the code.
See [source notes](references/source-notes.md).
