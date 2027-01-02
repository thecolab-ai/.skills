---
name: wellington-harbour-ferry-fares
description: "Look up New Zealand ferry fares on Wellington Harbour for Queens Wharf to Days Bay and Mātiu/Somes Island, including ten-trip prices, SuperGold conditions and the island visitor fee. No sailings or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "East by West Ferries"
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
  thecolab.source_url: "https://eastbywest.co.nz/ferry-services/queens-wharf-days-bay-trips/"
  thecolab.allowed_domains: "eastbywest.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Harbour ferry fares

Run inside this skill for a single East by West Ferries passenger fare table.

```sh
python3 scripts/cli.py days-bay --json
python3 scripts/cli.py somes
```

- [Queens Wharf to Days Bay](https://eastbywest.co.nz/ferry-services/queens-wharf-days-bay-trips/)
  has single, return and ten-trip prices. A dash becomes null or unlisted.
  A numeric zero is an explicit zero fare. Look for SuperGold time windows
  in the conditions. The student row's # has no matching note in this table.
- [Mātiu/Somes Island](https://eastbywest.co.nz/ferry-services/matiu-somes-island/)
  lists returns inclusive of the published visitor fee. Do not add it again.
  Keep the infant row as published, even where general fee wording differs.

Report passenger labels and conditions together, including ID, carer and
ticket requirements. All prices are NZD. Local times use Pacific/Auckland.
JSON gives results per passenger category and metadata with the source URL,
UTC retrieval, local valid-from date (`latest_data`), conditions and counts.
Paging is complete for the single fare table only. The operator gives no
end date here. Later changes are unknown. No timetables, availability,
booking, eligibility decisions, charters or bike prices.

Exit 2 indicates invalid input, 4 blocked or limited access, 5 a network
failure and 6 changed, incomplete or future-dated data.

[East by West Ferries](https://eastbywest.co.nz/terms-and-conditions/)
reserves all rights. Logos, trademarks and copyrights remain with their
owners. No open licence was identified. See [source notes](references/source-notes.md).

Robots.txt excludes /wp-json/ from crawling. This skill reads the route pages directly.
