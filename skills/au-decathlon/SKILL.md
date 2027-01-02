---
name: au-decathlon
description: "Find Australian Decathlon sports gear by category and check a product URL for size, seller and AUD price, including marketplace listings. Category previews are partial. No stock, delivery costs or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Decathlon Australia"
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
  thecolab.source_url: "https://www.decathlon.com.au/"
  thecolab.allowed_domains: "www.decathlon.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Decathlon Australia

Use a category keyword to discover links. Pass a clean Decathlon Australia
URL or its path, without tracking parameters, to read a category preview
or check one product model. Accented product slugs may be literal or
UTF-8 percent-encoded. All commands accept `--json`.

```bash
python3 scripts/cli.py categories "camping tents"
python3 scripts/cli.py category /c/mountain-sports/camping/tents-shelters-spare-parts/camping-tents.html --query MH100 --json
python3 scripts/cli.py product /p/3-person-camping-tent-mh100-fresh-black-quechua-8576111.html --json
```

- `categories` filters paths in the first category sitemap. Spaces match
  hyphens. The UTC `lastmod` applies only to the sitemap entry and may
  reflect generation time. Missing timestamps are null. Report the unknown
  timestamp count and any skipped invalid or duplicate sitemap positions.
  Counts cover the sitemap before keyword filtering and exclude empty slugs.
  A miss with skipped paths exits 6.
- `category` reads the embedded preview, typically up to 48 products.
  Optional `--query` matches part of a name, ignoring case. Treat this
  as partial even for an exact match. The site's two count fields can
  disagree. Neither is a reliable total. There is no paging here. Report
  skipped positions for unreadable or repeated product links. The checked
  count includes skipped products. A miss with damaged entries exits 6.
- `product` shows the seller, listed sizes, item IDs, EANs where supplied,
  and AUD prices for one model. Keep the size system and seller as given.
  The seller may be a marketplace partner. A deactivated item can still
  show a price. Never infer stock or an active offer. Missing or placeholder
  EANs are null. Report skipped option positions and partial coverage when
  a price or item cannot be verified.

Show the URL, retrieval time in UTC and whether the price comes from a
preview or product. Both are undated. The site gives no price validity
period. Delivery, member pricing, store prices and checkout are outside
scope. JSON uses `meta` and `results`. Report `returned` and `checked`
together. Only a fully verified product option list has `paging_complete=true`.
Exit 2 means invalid input or no match within the selected scope. Exit 4 means
blocked, 5 upstream unavailable, 6 missing or inconsistent data. A category
preview with no products also exits 6, because its zero counts sit in hidden
page data and no notice confirms them. Do not report the category as empty.

[Decathlon's terms](https://www.decathlon.com.au/s/terms-of-service)
grant limited, revocable access, navigation and website use. Decathlon
retains content rights and grants no right of commercial exploitation.
Default website prices are AUD including GST. See
[source notes](references/source-notes.md) for parsing details.
