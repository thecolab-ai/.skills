---
name: au-brotherhood-books
description: "Check secondhand book copies by ISBN-13 at Brotherhood Books Australia. Look up listed condition, cover, year and AUD price per copy. No reservations, delivery costs or guaranteed availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Brotherhood Books"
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
  thecolab.source_url: "https://www.brotherhoodbooks.org.au/"
  thecolab.allowed_domains: "www.brotherhoodbooks.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brotherhood Books secondhand copies

Use a print ISBN-13 to look up an Australian secondhand book. Spaces, quotes and
typographic dashes are accepted. This site refuses some cloud servers with HTTP 403.
Run it from a home connection.

```bash
python3 scripts/cli.py 9781760789022 --json
python3 scripts/cli.py 978-1-76078-106-4
```

- Return the title, author, ISBN, listing stock text and each copy's
  condition, cover, year label and AUD price. Copies can have different
  years or identical labels. Preserve each row. See the site's
  [condition guide](https://www.brotherhoodbooks.org.au/book-condition-guide).
- The single book result has a `copies` array. `meta.total` and `returned`
  give displayed and verified copy counts respectively. Report any
  `skipped_count` and `skipped` details. The optional `publication_year`
  belongs to the listing and can differ from individual copy labels.
  `meta.search.total` counts search hits, which
  can include other books. The search and book must each fit one page.
- Cite the URLs and UTC retrieval times in `meta` and `meta.search`. Neither
  price nor inventory has an update date. No shipping costs or reservations.
  The example ISBNs may sell out.
- Exit 2 for invalid input or no exact match among suggested books, 4 for blocks and rate limits,
  5 for unavailable service and 6 for changed, ambiguous or incomplete pages.
  No verified row leaves availability unknown. Never infer zero stock.

[Terms and conditions](https://www.brotherhoodbooks.org.au/terms-conditions)
say items cannot be reserved and are confirmed only after payment. This
lookup makes no purchases. No open licence or commercial reuse grant
identified. See [source notes](references/source-notes.md).

An explicit no-results notice for the requested ISBN exits 0, even when
the site suggests other ISBNs. Availability is unknown.
