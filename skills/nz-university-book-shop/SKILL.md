---
name: nz-university-book-shop
description: "Search University Book Shop in Dunedin, New Zealand by title or ISBN and check individual listings for author, ISBN, NZD price and availability. No textbook requirements, stock counts or delivery dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "University Book Shop Otago"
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
  thecolab.source_url: "https://www.unibooks.co.nz/"
  thecolab.allowed_domains: "www.unibooks.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University Book Shop Otago

Look up [Dunedin listings](https://www.unibooks.co.nz/) from this skill
directory. This site can time out on cloud servers. Use a home connection.

```bash
python3 scripts/cli.py search 9781988550558
python3 scripts/cli.py search "New Zealand" --page 2 --json
python3 scripts/cli.py book 18422 --json
```

- Search by title words or ISBN. The shop's search can also match authors
  and other editions. Pass a results page number to `--page`. Results
  cover one page at a time. Follow `next_page` until null.
- Use `book` with the numeric product ID to check the seller's ISBN
  before identifying an edition. Search cards do not show ISBNs. Keep
  absent author and ISBN fields unknown.
- Quote the title, listed NZD price, availability wording, link and UTC
  retrieval time. For sale listings, `price_nzd` is the discounted price.
  “On Order” gives no stock or arrival guarantee. The site
  supplies no listing update date, stock quantity or textbook requirements.
- Include the site's total, page and any partial warning. The site can
  show cards even when its footer reports zero results and zero pages.
  When `count_mismatch` is true, report the discrepancy between `card_count`
  and the footer range, plus any skipped entries. Never treat a partial
  result as exhaustive.
- A first search page exits 0 with no results only when it shows the shop's own
  "no product" sentence and the words you searched for. Stock is still unknown. Invalid input, a missing product ID or an out-of-range page exits 2, access limits 4, connection problems
  5 and unreadable responses 6.

The [terms](https://www.unibooks.co.nz/terms) state that prices are NZD,
freight is calculated separately and territorial rights may limit supply.
No open data licence identified. MIT applies to the code only.
See [source notes](references/source-notes.md).
