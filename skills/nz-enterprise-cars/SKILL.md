---
name: nz-enterprise-cars
description: "Find used cars in Enterprise Motor Group’s New Zealand listing index by branch or keywords. Check a stock number for an advertised NZ dollar price, on-road cost label, kilometres and dealer link. No finance quotes or availability guarantees."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Enterprise Motor Group"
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
  thecolab.source_url: "https://www.enterprisecars.co.nz/used-cars"
  thecolab.allowed_domains: "www.enterprisecars.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Enterprise Motor Group NZ listings

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --branch Gisborne --query Toyota --json
python3 scripts/cli.py --query "Mazda CX5" --json
python3 scripts/cli.py --stock GS108632
```

- Search the [dealer's listing index](https://www.enterprisecars.co.nz/sitemap.xml).
  The query matches all words as substrings in decoded vehicle URL terms,
  ignoring case and treating hyphens as spaces. Recognised model
  codes and two-part names match the model segment as a unit. CX‑5, CX 5
  and CX5 agree, as do X-Trail and XTrail. Use the make before numeric
  models, for example Mazda 3. For makes with numeric models, a one-
  to three-digit number after the make is treated as a model.
  Add `--keywords-only` to `--query` to match all words anywhere in
  the vehicle terms. Use this for trim names and broader searches.
  For example, `--query "Suzuki SX4" --keywords-only` can also find
  an S-Cross with SX4 in its trim. Separate words can match unrelated
  numbers in years or trims. Branch names match exactly
  with spaces or hyphens. Omit both options to browse. The sitemap can lag
  the dealer. Verify specifications on the linked listing.
- For a price use `--stock` alone with a returned stock number. The example
  may leave the index. Quote the dealer link, branch, kilometres, displayed
  NZ dollars and on-road cost wording. +ORC means extra. Include any
  `description_costs` alongside the price badge. Keep charges separate.
  Treat missing, withdrawn, ambiguously formatted or conflicting description
  charges and zero price placeholders as unknown. Never infer
  availability or finance. Stock lookups also return body_type, fuel,
  transmission, colour and seats from the specification tables. Null
  means missing, unreadable or conflicting. Never infer these from URL terms.
- Give UTC retrieval time. `latest_data` is the sitemap modification time.
  Each `page_modified` is the listing page timestamp with source offset.
  The date of the price is unknown. Report index total, matches and skipped
  entries if partial. Check `truncated` and raise `--limit` from 20 up to
  1000 as needed. See [source notes](references/source-notes.md).

[Enterprise's terms](https://www.enterprisecars.co.nz/terms-and-conditions)
warn that vehicle details and prices may change and ask users to confirm
them with the dealer. Copyright Enterprise Motor Group. No open licence
found. [robots.txt](https://www.enterprisecars.co.nz/robots.txt) allows
general search and disallows several named bots and AI training.

An empty sitemap or unreadable entries that may hide a match give exit 6. Stock is unknown.
