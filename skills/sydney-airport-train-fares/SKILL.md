---
name: sydney-airport-train-fares
description: "Look up Australian Sydney Airport Link train fare examples between Domestic or International and the City or Kings Cross. Returns adult and child peak and off-peak gate pass, rail and total amounts, machine maxima or the inter-terminal train price. No fare calculation, weekly caps, eligibility checks or ticket sales."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "transport"
  thecolab.source_owner: "AirportLink Pty Ltd"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://airportlink.com.au/trip-information/price/"
  thecolab.allowed_domains: "airportlink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney airport train fares

Run from the skill folder. Each lookup reads one Airport Link page.

```bash
python3 scripts/cli.py city --passenger adult --period off-peak
python3 scripts/cli.py city --passenger child --period maximum --json
python3 scripts/cli.py transfer --json
```

- [City prices](https://airportlink.com.au/trip-information/price/) are indicative between either Sydney Airport station and the City stations or Kings Cross. Omit filters for the full listing. Select `adult` or `child` and `peak`, `off-peak` or `maximum`. The latter is the maximum single-ticket charge at a machine. Each printed total already includes both the airport gate pass and the rail component.
- [Terminal transfer](https://airportlink.com.au/trip-information/terminal-transfer/) gives only the advertised one-way train price between Domestic and International. It is undated and has no passenger or period breakdown. Filters here and unknown values exit 2.
- Give AUD amounts, source link, UTC retrieval time, source month if known and warnings. Dates use Australia/Sydney. Fare examples may be outdated. Preserve the child note. Never assume a bank card gets a child fare. The [operator's payment page](https://airportlink.com.au/trip-information/opal-cards-contactless/) describes adult contactless fares. See [Transport for NSW](https://transportnsw.info/travel-info/airport-travel/getting-to-from-sydney-airport) for payment rules. No other destinations, eligibility, caps, peak time determinations or booking.

Copyright AirportLink Pty Ltd, all rights reserved as stated in the [site footer](https://airportlink.com.au/trip-information/price/). No open licence found. Check permission for redistribution. [robots.txt](https://airportlink.com.au/robots.txt) returned 404 when checked.

See [source notes](references/source-notes.md). The CLI uses `scripts/provenance.py`. Checks live in `scripts/test_contract.py` and `scripts/smoke_test.py`.
