---
name: au-sendle
description: "Check Sendle Australia's estimated domestic and international delivery times, including to New Zealand, or the published Sydney Tier 4 Standard parcel rates. No tracking, individual quotes, tier eligibility or delivery dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Sendle"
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
  thecolab.source_url: "https://www.sendle.com/domestic"
  thecolab.allowed_domains: "www.sendle.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sendle Australia

Read one published table. These commands do not send a parcel or ask for
an individual quote.

```bash
python3 skills/au-sendle/scripts/cli.py domestic
python3 skills/au-sendle/scripts/cli.py international --json
python3 skills/au-sendle/scripts/cli.py rates --json
```

- [Domestic](https://www.sendle.com/domestic) and
  [international](https://www.sendle.com/international-delivery)
  ranges are **estimated business days from pickup**. Name the service
  and destination column. Include the table note. No effective date is
  stated and current times are unknown. Do not promise a delivery date.
- `rates` reads the [domestic](https://www.sendle.com/domestic) page's
  default **Standard from Sydney, Tier 4 ($1,000+ per month)** table.
  Give both weight and volume. Dollars are assumed AUD on the Australian
  page. GST and fuel surcharge are included. Keep every **from** prefix.
  These are column minima across zones. The price columns and domestic
  delivery regions have different labels. Do not join them. Other tiers,
  origins, promotions, destination pricing and eligibility are unknown.
- Cite the source URL and UTC retrieval time. For rates, `latest_data`
  is the page's price cache timestamp in UTC. No effective date is given.
  When `meta.needs_refresh` is true, include the warning that Sendle has
  flagged the displayed prices for refresh and they may change after page load.
  All rows of the single selected table are returned. Invalid input exits
  2, blocked or limited 4, network error 5, stale cache or layout change 6.

Sendle reserves all rights in its page footer. Its
[Delivery Terms and Conditions](https://www.sendle.com/terms) describe
bookings, charges and possible additional costs. No open licence or
commercial reuse grant found. See [source notes](references/source-notes.md).
