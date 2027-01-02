---
name: auckland-public-transport-fares
description: "Look up Auckland Transport public fares in New Zealand for CityLink, bus and train zones, or ferry routes. Includes AT HOP, contactless and cash fare tables, concession and cap notes. No journey calculations, eligibility checks, bookings or monthly passes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://at.govt.nz/bus-train-ferry/fares-and-discounts"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Public Transport Fares

Read the NZD amounts Auckland Transport (AT) publishes for CityLink and zone-based bus and train travel, or for a specific ferry route. Use for personal, non-commercial lookups only.

```bash
python3 scripts/cli.py bus-train Adult --json
python3 scripts/cli.py bus-train Child
python3 scripts/cli.py ferry Devonport --json
python3 scripts/cli.py ferry Rakino
python3 scripts/cli.py ferry "Island Direct" --json
```

Omit the search text for all sections of that mode. Bus and train queries match passenger headings. Ferry queries match a destination, its connection or an operator in the heading. Matching ignores case and macrons. Check both endpoints and the operator. AT may list the same route from both ends.

- Read `meta.conditions`, each section's `notes` and any `warning` alongside the tables. Preserve the published column labels and amounts. Cash fare is a price category. AT says cash and EFTPOS are not accepted on buses.
- [Bus and train fares](https://at.govt.nz/bus-train-ferry/fares-and-discounts/bus-and-train-fares) show CityLink separately from the zones. Under-fives and SuperGold have text rules. This lookup does not assign zones, determine eligibility or price a journey.
- [Ferry fares](https://at.govt.nz/bus-train-ferry/fares-and-discounts/ferry-fares) include one-way tables, route exceptions and separately labelled Rakino trip products. Rangitoto has no AT price table. Island Direct mentions contactless payment but lists no separate contactless price. An absent amount is unknown. Monthly passes, service status and bookings are outside scope.
- JSON `total` and `listed` count matching and published sections. `latest_data` is AT's page update date in Pacific/Auckland, separate from the UTC retrieval time and any effective date. If the page is over a year old report that current fares are unknown.
- Unknown filters exit 2, access refusals 4, network failures 5 and changed or incomplete pages 6. See [source notes](references/source-notes.md).

## Use and attribution

The [AT platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use) limit access to personal and domestic service enquiries and authorised business with AT. The [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement) allows a single copy for personal, non-commercial use. Reproduce information accurately, acknowledge Auckland Transport and its copyright, and avoid misleading or derogatory use. Marks require permission.
