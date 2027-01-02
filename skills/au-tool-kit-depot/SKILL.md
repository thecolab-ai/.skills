---
name: au-tool-kit-depot
description: "Browse Tool Kit Depot Australia Instant Bonus Deals pages for tools, SKU, AUD guest prices and explicit Sale or Clearance labels. Personal use only. No store stock, member offers or bonus eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Blackwoods Tool Kit Depot"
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
  thecolab.source_url: "https://toolkitdepot.com.au/instant-bonus-deals/"
  thecolab.allowed_domains: "toolkitdepot.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tool Kit Depot Australia deals

Read a single page of Instant Bonus Deals. The Clearance navigation link
currently leads here. Only treat a product as clearance when labelled.
This covers one promotion category, with no claim to list all discounts.

```bash
python3 skills/au-tool-kit-depot/scripts/cli.py
python3 skills/au-tool-kit-depot/scripts/cli.py --page 2 --json
```

Return the listing title including Order In qualifiers, SKU, product link,
guest price in AUD including tax, and explicit Sale or Clearance label and
Was price if present. A missing label means no such marker appeared.
Price dates and promotional validity are unknown. No stock, redemption,
member price or dispatch claims.

Use `--json` on any page. Meta includes source URL, UTC retrieval time and
latest_data (null, no update date). page_total counts this page. total is
unknown across multiple pages. Follow next_page only when present and wait
at least 10 seconds between requests per robots.txt. paging_complete means
the last page was reached. Earlier pages are separate requests. Listings
can move. Exit 2 means invalid input, 4 blocked or limited, 5 network failure
and 6 an unexpected, redirected or incomplete listing.

[Website terms](https://toolkitdepot.com.au/terms_and_conditions/) limit use
and copying of portions to personal use. Copyright remains with the owner.
Prices may change and stores may lack listed products. See
[the source notes](references/source-notes.md).
