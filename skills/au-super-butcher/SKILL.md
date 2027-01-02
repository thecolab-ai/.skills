---
name: au-super-butcher
description: "Look up Super Butcher meat specials in Australia by cut, weight or pack, with listed AUD prices and online availability. No branch stock, order totals or delivery checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Super Butcher"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://superbutcher.com.au/collections/this-weeks-specials"
  thecolab.allowed_domains: "superbutcher.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Super Butcher specials

Run from the skill folder. Use the full collection first as products rotate.

```bash
python3 scripts/cli.py weekly --json
python3 scripts/cli.py weekly pork
python3 scripts/cli.py weekly "rib fillet 4 kg" --json
python3 scripts/cli.py specials steaks --json
```

- `weekly` reads [This Week's Specials](https://superbutcher.com.au/collections/this-weeks-specials). The store's separate [All Specials](https://superbutcher.com.au/collections/weekly-specials-cheap-meat) link is `specials`. Membership can differ.
- Search part of a product, option, vendor or product type, ignoring case, accents, quotes and dash styles. A weight like `4 kg` matches a whole printed size. Supply the full range for a label like `3.8–4.4 kg`. A cut and weight can appear in separate fields. Blank or unmatched filters exit 2. A missing product here says nothing about regular stock.
- Quote the exact title and option together with the AUD variant price. A title may include a per-kg rate or the only pack size. “Default Title” means no separate option label. Preserve weight ranges. The JSON comparison price is the merchant's compare-at field, possibly null. It gives no price history.
- Include the online availability flag, variant link, source and UTC retrieval time. Stock can change. Promotion dates, branch inventory, final weight, delivery eligibility and checkout charges are unknown.
- JSON includes `vendor` and `product_type` where supplied, matched variants, the count flagged available online (`available_matches`), collection totals and pages checked including the empty end page. `latest_data` is null. Variant updated_at can be the feed request time. Catalogue updates do not establish when a price changed or when a special ends.
- Report `skipped_count` and `skipped_records` when present. Counts cover verified rows. An unconfirmed match with skipped records exits 6.
- Access refusals exit 4, network failures 5 and unverifiable feeds 6. A verified empty collection returns success with no products. See [source notes](references/source-notes.md).

[Super Butcher terms](https://superbutcher.com.au/policies/terms-of-service) prohibit reproduction except in accordance with the copyright notice. Site information can change without notice.

The shop’s robots.txt excludes sorted and combined collection filters, which this lookup avoids.
