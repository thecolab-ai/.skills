---
name: nsw-palm-beach-ferries
description: "Check Australian Palm Beach Ferries prices in NSW for Ettalong Beach, Wagstaffe, the direct Hop and Basin services. Returns single fares, passenger conditions and the freight and bicycle price guide. Excludes timetables, bookings and eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Palm Beach Ferries"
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
  thecolab.source_url: "https://palmbeachferries.com.au/prices/"
  thecolab.allowed_domains: "palmbeachferries.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Palm Beach Ferries prices

Use the operator's [NSW fares page](https://palmbeachferries.com.au/prices/) for single ticket prices and the freight guide in Australian dollars.

```sh
python3 skills/nsw-palm-beach-ferries/scripts/cli.py --service hop
python3 skills/nsw-palm-beach-ferries/scripts/cli.py --json
```

- Omit `--service` for all tickets. Choose `ettalong` for Palm Beach via Wagstaffe including the separate Hop row, `hop` for Wagstaffe to/from Ettalong Beach only, or `basin` for the Basin route. The Hop fare applies to all three passenger categories. Keep it separate from any Hopper pass.
- Quote the route, ticket, price, printed year, conditions and payment wording together. Freight categories and examples appear for every query and are a guide at the crew's discretion. No return ticket calculations, pass prices, eligibility checks, bookings or sailing information.
- JSON `results` contains matching tickets. `meta` includes the source URL, UTC retrieval time, `latest_data` (printed fare year), counts, payment, conditions and freight. The page gives no exact validity dates. If the printed year predates the current year in Australia/Sydney, quote the warning in `meta.warnings` with the prices. Their current validity is unknown. A missing, ambiguous or future year fails the lookup.
- When `meta.partial` is true, report the combined `skipped_count`, service and ticket names in `skipped_fares` and categories in `skipped_freight`. Hidden, withdrawn or malformed prices are unknown. The ticket total includes skipped fares. `freight_count` counts verified freight prices. If no verified fare matches the requested service, the command exits 6.
- Errors return exit 2 for invalid input, 4 for refusal or rate limiting, 5 for network failure or 6 for unverifiable data. Treat an error as unknown.

Palm Beach Ferries publishes [conditions of carriage](https://palmbeachferries.com.au/general-terms-conditions/) for travel with FantaSea Pty Ltd. The fare sheet gives the payment and concession text returned here. No open licence was found for the prices. Check permission for commercial reuse. See [source notes](references/source-notes.md).
