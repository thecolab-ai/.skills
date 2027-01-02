---
name: nt-myfuel
description: "Check MyFuel NT fuel prices in Australian cents per litre for Northern Territory outlets by suburb, postcode, station name and fuel, including diesel and low aromatic fuel. Shows listed unavailability, reasons and ETAs. No confirmed stock, future prices or trip planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Northern Territory Government (MyFuel NT)"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://myfuelnt.nt.gov.au/"
  thecolab.allowed_domains: "myfuelnt.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MyFuel NT

Use `scripts/cli.py` to look up Northern Territory fuel prices from the [All NT map](https://myfuelnt.nt.gov.au/Home/Results?Location=-19.23,133.21&FuelCode=ALL&Zoom=5). For private study or research where permitted by the [NT Government copyright terms](https://nt.gov.au/page/copyright-disclaimer-and-privacy). Reproduction or reuse requires permission, an express licence or applicable fair dealing for private study, research, criticism or review. No commercial reuse licence was identified.

```bash
python3 scripts/cli.py --postcode 0800 --fuel U91
python3 scripts/cli.py --suburb "Alice Springs" --fuel LAF --json
python3 scripts/cli.py --outlet "Douglas Daly" --json
python3 scripts/cli.py --suburb Darwin --fuel diesel
```

All filters are optional and combine with AND. Use four-digit postcodes, exact suburb names or part of the outlet name. Text matching ignores case, accents, quotes and differences in dash punctuation. Darwin as a suburb does not include the surrounding suburbs. Unknown values and searches without matches return errors. Omit filters for the full map payload.

- Use an exact fuel code or full map label such as `Diesel`, `Premium Diesel` or `Low Aromatic Fuel`. DL is diesel, PD premium diesel, LAF low aromatic fuel, U91 unleaded 91, P95 and P98 premium grades, E10 and E85 ethanol blends, B20 biodiesel blend and LPG autogas. Do not substitute grades.
- Report `price_cents_per_litre` in Australian cents per litre with the outlet address, fuel, map URL and UTC retrieval time. The site gives no per-price timestamp. Current pump price and stock are unknown. The map excludes scheduled changes from the current price field.
- `listed_available` is the published flag for that fuel. A false or unknown flag suppresses the price. A null flag means availability unknown. Report any skipped records named in the partial-map warning. Null means price unknown. Include the warning naming any listed fuels with missing or invalid prices. Never quote a zero price. An empty fuel list means the map did not supply fuel details. With `--fuel`, only outlets listing that grade are returned, including those marked unavailable.
- For unavailable entries, quote `unavailable_reason` and `unavailable_eta` when supplied. Keep the published day/month/year or TBD. Dates can be stale and do not confirm resupply.
- The result covers the embedded map only. Include the printed state for border outlets. Inactive outlets are counted separately. Give the returned and readable active map totals for both outlets and fuel entries. The site supplies no independent overall count. Dates in the NT are local ACST (UTC+09:30 year-round).

See [source notes](references/source-notes.md) for parsing and verification.

A lookup with no verified match exits 6 when records were skipped. A filter miss on a complete map exits 2.
