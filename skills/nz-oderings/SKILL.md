---
name: nz-oderings
description: "Check Oderings New Zealand garden centre specials and seasonal picks by name. Show per-item NZD listings and any visible previous price. No branch stock, delivery dates or discount guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Oderings"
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
  thecolab.source_url: "https://www.oderings.co.nz/specials-seasonal-picks/specials-products-__I.710724"
  thecolab.allowed_domains: "www.oderings.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Oderings specials and seasonal picks

Run from the skill folder. Omit the name to list the public grid, or supply a
case-insensitive substring. Seasonal products change, so a search can have no match.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Lime"
```

Report the listing name, link, NZD price per item and retrieval time (UTC).
`previous_nzd` is the visible comparison amount. A null means none is shown.
Keep the page's conditions with the prices. Pack sizes and prices can vary by
island. The page gives a weekly window in NZ local time without calendar dates
or an update timestamp. Do not infer sale dates, a discount or branch availability.

The [specials page](https://www.oderings.co.nz/specials-seasonal-picks/specials-products-__I.710724)
gives no verified catalogue total. Treat the response as partial even when
every card parses. Report skipped cards. See [source notes](references/source-notes.md)
for counts, errors and tests.

The [shop terms](https://www.oderings.co.nz/terms-conditions/online-shop-terms-conditions-__I.11177)
say prices include GST unless stated otherwise. The
[website policy](https://www.oderings.co.nz/terms-conditions/oderings-ltd-website-operating-policy-legal-disclaimer-__I.131)
allows changes without notice. No open reuse licence was identified.
