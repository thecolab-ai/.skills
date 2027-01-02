---
name: nz-unity-books
description: "Check Unity Books New Zealand product links for Auckland and Wellington stock labels, NZD price, ISBN, format and publication date. Discover books on the homepage. No full catalogue search, reservations or stock quantities."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Unity Books"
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
  thecolab.source_url: "https://www.unitybooks.co.nz/"
  thecolab.allowed_domains: "www.unitybooks.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Unity Books New Zealand

Check a specific book edition at Unity Books. Run from this skill directory
using Python 3.10+ and a network connection. No account or key needed.

```bash
python3 scripts/cli.py covers --json
python3 scripts/cli.py book may-we-feed-the-king-1
python3 scripts/cli.py book https://www.unitybooks.co.nz/products/millie-from-milford --json
```

- `covers` lists the distinct book links in the homepage cover grid. The grid
  has no pagination. Other promotions and the rest of the catalogue are outside
  the total. Report `meta.skipped_count` and affected cards from `meta.skipped`
  for partial grids. These count individual responsive cards before deduplication.
  For a title outside the grid, use its canonical product URL.
- `book` accepts a handle or canonical URL, including a `#description` link.
  Bare handles tolerate case, macrons, curly quotes and dash variants.
  Check the title, ISBN and any stated format before
  quoting the NZD price and the exact Auckland (AUCK) and Wellington (WGTN)
  labels. “ON ITS WAY” gives no arrival date. No stock quantities, separate
  little Unity inventory, reservations or purchases.
- Cite the source URL and UTC retrieval time. The publication date is for the
  edition. The byline preserves contributor roles. The result's `publisher`
  is the book publisher, while `meta.publisher` identifies Unity Books.
  Missing byline, publisher, pages, format and publication date are null. A listed zero
  price does not confirm the book is free. Price and inventory have no stated update time and may have changed.
  A missing page or field gives no evidence that a book is sold out.

The [terms and conditions](https://www.unitybooks.co.nz/terms-and-conditions)
describe purchases, faults, refunds and pickup. The footer reserves all rights to
Unity Books Wellington Ltd. No open licence for site content is stated.

See `references/source-notes.md` for parsing limits. Omit `--json` for text.
`scripts/provenance.py` builds the JSON envelope. `scripts/test_contract.py`
checks the offline contract and `scripts/smoke_test.py` checks fixtures and two live pages.

If both responsive grids have no verifiable covers, the command exits 6.
Book availability remains unknown.
