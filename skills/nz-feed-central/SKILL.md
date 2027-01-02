---
name: nz-feed-central
description: "Check Feed Central New Zealand horse feed, hay, chaff and livestock supply prices including GST. Find vendors, pack labels, variant options and web availability flags. No in-store quantities, delivery quotes or feeding advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Feed Central"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://feedcentral.co.nz"
  thecolab.allowed_domains: "feedcentral.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Feed Central NZ

Use [Feed Central](https://feedcentral.co.nz) for personal reference when checking hay, chaff, livestock or horse feed prices.

```bash
python3 scripts/cli.py hay-chaff --query "hay bag"
python3 scripts/cli.py livestock --query "meadow hay" --json
python3 scripts/cli.py horse-feed --query "future feeds" --json
```

Choose hay-chaff, livestock or horse-feed. Without a query the command reads the entire selected retail collection. Each query word must occur in the title, vendor, option or SKU. Matching ignores case, macrons, curly quotes and dash styles. Counts distinguish products from listed variants.

Quote the exact pack label and NZD price including GST per listed option. Report pickup and preorder tags, `description_restrictions` and `availability_warning` alongside the raw `available_online` flag. Even a true flag can accompany an in-store-only badge or a preorder restriction. Only standalone pickup and preorder labels are checked in descriptions. Where these are absent, other restrictions and delivery remain unknown. A false flag can include in-store-only listings. Physical stock, freight and discounts are unconfirmed. Null prices are unknown. Link the variant and include UTC retrieval time. Product update dates are unknown. Report any skipped records in `meta.skipped`.

[Terms and conditions](https://feedcentral.co.nz/pages/terms-conditions) restrict use to personal, non-transferable access and prohibit public, commercial or unauthorised distribution. Do not redistribute results. See [source notes](references/source-notes.md).

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.

A verified empty listing exits 0 and includes a coverage warning.
