---
name: nz-getaway-motorhomes
description: "Find used campervans and motorhomes in Getaway’s New Zealand catalogue by sleeping berths, location, model or stock number. Check NZ dollar asking prices, kilometres and coming-soon titles. Excludes live availability, finance and rentals."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Getaway Motorhome Sales"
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
  thecolab.source_url: "https://www.getawaymotorhomesales.co.nz/catalog"
  thecolab.allowed_domains: "www.getawaymotorhomesales.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Getaway used motorhomes and campervans

Run in this directory with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --location Christchurch --berths 4 --json
python3 scripts/cli.py --query Ducato --json
```

- Omit filters to read the full [Getaway catalogue](https://www.getawaymotorhomesales.co.nz/catalog).
  Use the exact listed city and sleeping capacity. The query matches a
  substring of the title or combined make and model, or an exact stock
  number. Text filters ignore case, accents, quotes and dash variants.
- Quote the title **including COMING SOON**, advertised NZ dollars,
  manufacture year, kilometres, location, stock number and vehicle link.
  Use `price_nzd` as the asking price. A non-null `previous_price_nzd`
  is the earlier price shown beside it. Sleeping berths do not establish
  the number of legal travel seats. Availability,
  on-road charges, price date and condition are unverified.
- Give the catalogue URL and UTC retrieval time. The listing has no
  publication date. Report the source total, matches and any skipped
  names, positions and links when partial. This is a single unpaged listing.

© Travvia. All rights reserved. The [privacy policy](https://www.getawaymotorhomesales.co.nz/privacy-policy)
covers personal information. No open reuse licence or commercial reuse
permission found. See [source notes](references/source-notes.md).

An empty ItemList alone cannot verify stock and exits 6. A filtered miss in a populated catalogue exits 2, or 6 if any card was unreadable.
