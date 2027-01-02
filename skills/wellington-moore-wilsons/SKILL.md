---
name: wellington-moore-wilsons
description: "Look up Moore Wilson's Wellington and Wairarapa, New Zealand online collections, product prices in NZD, pack sizes and unit price labels. Use for listed online prices only, without store inventory or trade pricing."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Moore Wilson's"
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
  thecolab.source_url: "https://www.moorewilsons.co.nz/collections"
  thecolab.allowed_domains: "www.moorewilsons.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Moore Wilson’s online prices

From the skill folder, run with Python 3.10+ and public internet access.
Omit `--json` for text. No login is needed.

```bash
python3 scripts/cli.py collections acme --json
python3 scripts/cli.py prices acme --pages 3 --json
```

- `collections` lists the shop's collection handles and links from its
  [sitemap index](https://www.moorewilsons.co.nz/sitemap.xml). An optional
  quoted query matches all words as substrings of a handle. Use the exact
  returned handle for `prices`. No matching handle exits 2.
- A collection page with no products exits 6, because the shop does not say
  that there are none.
- `prices` reads visible [shop](https://www.moorewilsons.co.nz/collections)
  cards in order. Quote `prices_nzd` with its pack, each, case and unit labels
  as printed. Retain the product name and any badges such as Sold Out.
  Missing badges leave stock unknown. No branch availability or trade rates.
- Each request reads up to three collection pages by default. Set `--pages`
  from 1 to 10. Report `meta.partial`, `skipped`, `returned` and `total_seen`.
  If `paging_complete` is false, give the next page link in `next_url`.
  A limited result cannot establish an absent product or the full count.
- `retrieved_at` is UTC. `lastmod` and `collection_lastmod` are sitemap
  timestamps for the collection. The cards give no price effective date.
  An older sitemap timestamp alone says nothing about price freshness.

## Source and reuse

[Moore Wilson’s](https://www.moorewilsons.co.nz/) links its terms text back
to the homepage. No separate public reuse licence was found. Do not assume
permission for redistribution or commercial reuse. See [source notes](references/source-notes.md).

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for a bounded live check.

Robots.txt excludes /search and certain filtered or sorted collection URLs, so use the public listings and their ordinary pagination.
