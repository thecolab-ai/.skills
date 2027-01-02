---
name: au-lounge-lovers
description: "Check Australian Lounge Lovers furniture prices by category page, including sale prices, extra discounts and offers applied at checkout. No stock, shipping or cart totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Lounge Lovers"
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
  thecolab.source_url: "https://www.loungelovers.com.au/"
  thecolab.allowed_domains: "www.loungelovers.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lounge Lovers Australia

Read one furniture category page by its path or clean URL. Use the site
menu to find paths. A leading or trailing slash is optional. A pasted
`?page=2` works like `--page 2`. Conflicting page numbers and other query
parameters are rejected. Spaces and dashes in names such as `"Sofa Beds"`
map to hyphens. Leave at least ten seconds between requests.

```bash
python3 skills/au-lounge-lovers/scripts/cli.py sofa-beds
python3 skills/au-lounge-lovers/scripts/cli.py sofa-beds --page 2 --json
python3 skills/au-lounge-lovers/scripts/cli.py sale/sofas-sale
```

Report the displayed AUD price for the named configuration and keep any
other prices separate. The original amount is the site's comparison
price. A checkout amount is an advertised conditional offer. Preserve
extra discount labels, including discounts already applied. Do not apply
discounts or infer savings, eligibility, stock, other colour prices,
delivery, assembly or the amount payable.

JSON includes the full card text (which can repeat prices for accessibility),
product links, amounts in whole AUD and null for unlisted amounts.
`offer_label` preserves the extra price label such as an applied discount
or a checkout offer. Other badges remain in `listing`.
Meta includes source URL, UTC retrieval time, page range and category
total. No listing update date or offer validity check. Follow next_page
until paging_complete. Each call only returns the requested page, so even
the last page can be partial. Products can move between requests.

Exit 2 invalid input or 404, 4 blocked, 5 network failure, 6 changed,
incomplete or unsupported page.
[Lounge Lovers terms](https://www.loungelovers.com.au/terms-conditions)
state that prices include GST where applicable and can change. Advertised
savings may use RRP and offers have exclusions. No open licence identified.
See [source notes](references/source-notes.md).

Robots.txt asks listed AI crawlers to wait ten seconds between requests and restricts account, checkout and filtered URLs.

Report the count, positions and available names of skipped cards on a partial page. The source total includes those cards.

A first page explicitly showing 0-0 of 0 with no conflicting cards, paging or service errors exits 0. Unverified pages exit 6. Availability remains unknown.
