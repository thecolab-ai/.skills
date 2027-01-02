---
name: nz-onehunga-stationery-packs
description: "Look up Auckland school stationery packs by school year and title at Onehunga Books and Stationery in New Zealand. Get room or class wording, NZD prices including GST and published pack descriptions by code. No store stock or school requirements."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Onehunga Books & Stationery"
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
  thecolab.source_url: "https://www.obsonline.co.nz/school-stationery-packs/g42.aspx"
  thecolab.allowed_domains: "www.obsonline.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Onehunga school stationery packs

Search the [School Stationery Packs category](https://www.obsonline.co.nz/school-stationery-packs/g42.aspx)
from this directory. Use the school year as printed on the pack.

```sh
python3 scripts/cli.py 2027 --title "Waterlea Year 2"
python3 scripts/cli.py 2027 --code RISYR7 --json
```

- Search for a case-insensitive title fragment, such as a school name.
  A school fragment can precede a printed qualifier such as `Year 2`,
  `Room 1–4` or `Term 3` even with other words in between. Use the school
  alone for room lists or shared years. Keep full room, team, term and class qualifiers. This returns items with
  “stationery pack” in the title. Totals count packs for the printed year
  across the category, excluding individual supplies and separate ACG lists.
- Use one returned code with the same year to read the seller's description.
  Keep its quantities and any conditions as printed. Some descriptions
  contain no item list. Pack contents and school requirements may differ.
- Cite product link and UTC retrieval time. NZD prices include GST and
  can change without notice. `comparison_nzd` is the crossed-out amount
  on a marked sale listing when verified. A null means unknown. Pack year is separate from the unknown price
  date. Older packs can remain listed. No stock or dispatch claims.
- The lookup reads up to four category pages and one detail page. No match in a populated category
  or invalid arguments exit 2, blocked access 4 and network failure 5.
  Report `skipped_count` and `skipped` for partial listings. Totals cover
  verified packs only. Unverifiable pagination or detail, no usable packs
  or a miss with skipped cards exits 6.

## Terms

[Onehunga Books & Stationery](https://www.obsonline.co.nz/page/terms-and-conditions.aspx)
reserves all rights. It says prices include GST and prices and availability
can change without notice. No open licence or commercial reuse grant
identified. Check permission for reuse. MIT covers the code.
See [source notes](references/source-notes.md).

A catalogue page without product cards exits 6. Stock and school requirements remain unknown.
