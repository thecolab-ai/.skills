---
name: perth-herdsman-market
description: "Check Perth grocery catering prices at The Herdsman Market in Churchlands, Western Australia. Search online products or look up a seafood, platter or family meal price by variant. Personal use only. No pickup slots, store inventory or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "shopping"
  thecolab.source_owner: "The Herdsman Market"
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
  thecolab.source_url: "https://theherdsman.com.au/shop/"
  thecolab.allowed_domains: "theherdsman.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Herdsman Market pickup prices

For personal, non-commercial lookups only. Run from this skill directory.

```sh
python3 scripts/cli.py --search trifle
python3 scripts/cli.py --item exmouth-large-cooked-prawns --json
python3 scripts/cli.py --item sandwich-platter-2
```

- Search uses the store's keyword matching, which may include descriptive text. Use a returned slug with `--item` for option values and prices. Keep the pack and product name together. Never infer a per-kilo price.
- Check `meta.partial` and quote the warning. When the page's offer count differs from the catalogue, only the options with matching variant IDs and page prices are shown. Other choices may have no verified price. A null option (None in text output) means the store left that attribute unspecified. Keep the listed weight and price without assuming a variety. A dropdown entry alone does not establish stock.
- Prices are AUD, including GST unless stated otherwise. The online stock and backorder flags are catalogue labels. Report the warning even when the item appears in stock. Pickup slots, date exclusions, seasonal cutoffs, substitutions and in-store quantities are unknown. See the [catering page](https://theherdsman.com.au/shop/) before relying on a price.
- Search reports the total products retrieved across pages. When the store answers with nothing, a second request asks for its own total. A total of zero exits 0 with no results, and a missing or different total exits 6. No results does not show what is sold in store. A product lookup also checks the item page. Its modification date (`latest_data`, WA local time, AWST UTC+8) can differ from a price change. The store supplies no price timestamp. Search supplies no modification date. Report the UTC retrieval time.
- [Market terms](https://theherdsman.com.au/terms/) prohibit commercial scraping and resale of data. No reuse licence identified. The store can change prices, limit quantities or reject orders. Online orders are for collection at Churchlands unless stated otherwise. This skill cannot order or check collection dates.

See [source notes](references/source-notes.md).
