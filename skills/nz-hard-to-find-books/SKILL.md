---
name: nz-hard-to-find-books
description: "Search Hard To Find Books New Zealand second-hand stock by keyword. Returns listed prices, copy IDs, authors, publisher lines and seller descriptions including edition and condition notes. No store availability or independent grading."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hard To Find Books Limited"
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
  thecolab.source_url: "https://www.hardtofind.co.nz/book/advancedsearch"
  thecolab.allowed_domains: "www.hardtofind.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hard To Find Books

Find second-hand copies in the [online catalogue](https://www.hardtofind.co.nz/).
Run one command from this directory. Wait at least ten seconds between
requests as specified in [robots.txt](https://www.hardtofind.co.nz/robots.txt).

```bash
python3 scripts/cli.py kiwi
python3 scripts/cli.py tolkien --page 2 --json
python3 scripts/cli.py "Māori" --literal
```

- Search by title, author or keywords. Several copies can have the same title.
  The catalogue treats punctuation and macrons literally. The command
  searches without accents, uses spaces for dashes and straightens apostrophes.
  Report the actual terms when changed. Use `--literal` to preserve accents
  and punctuation for an exact spelling. Keep the same mode on later pages.
- Quote each copy ID, listed NZD price and link. Attribute edition and
  condition to the shop's `description`. Check the title and language, as
  keyword hits can include translations or related works. Leave missing fields unknown.
- Each request reads one page of up to 20 listings. Include the page, total,
  next page and any skipped records. A null next page means the end of the
  search. Only a complete single page has `paging_complete` true.
- Report the UTC retrieval time. The shop says online stock is in Dunedin
  and listings update daily. It gives no individual update dates or
  guarantee a copy is still available. A publisher line may include a year.
- Invalid input or a page past the end exits 2, access limits 4, connection problems
  5 and unreadable responses 6.

The [shipping and returns page](https://www.hardtofind.co.nz/refund-and-returns)
states prices in New Zealand dollars. Shipping is separate. The shop reserves
all rights. No open data licence identified. MIT applies to the code only.
See [source notes](references/source-notes.md).

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
