---
name: nt-airport-parking
description: "Look up published car park prices and free time bands at Darwin International Airport (DRW) and Alice Springs Airport (ASP) in the Northern Territory, Australia. Includes additional day charges, Darwin Stop & Go and published access notes. No bookings, quotes or cost calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Darwin International Airport and Alice Springs Airport"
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
  thecolab.source_url: "https://www.darwinairport.com.au/parking-and-transport"
  thecolab.allowed_domains: "www.darwinairport.com.au,www.alicespringsairport.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Darwin and Alice Springs airport parking

From the skill folder, use Python 3.10+ and network access.

```sh
python3 scripts/cli.py --airport DRW --park long
python3 scripts/cli.py --airport ASP --json
```

Choose DRW for Darwin or ASP for Alice Springs. Omit `--park` for all
options there. A case-insensitive name fragment can match more than one.
Use `--park "Stop & Go"` for Darwin’s free option. It is listed separately
on an option card. Preserve both the “under” and “within” wording and leave
the exact boundary unresolved. Do not combine it with Short stay parking.
Use `access_notes` for listed access, walking times, opening hours or clearance
where available. An empty list means no verified notes.

Return the published duration and price strings together, including zeroes,
and relay each park's warnings. Dollar amounts are assumed AUD. Darwin
labels its comparison tables as drive-up prices. Alice Springs has a general comparison table.
Neither supplies a rate date. Quote the airport, URL and retrieval time in
UTC. Report matches out of total, partial results and skipped entries.

The tables may leave gaps or ambiguous boundaries. Do not assign a rate
to an unlisted interval or add daily charges. Online discounts, availability
and bookings are outside scope.

[Darwin](https://www.darwinairport.com.au/parking-and-transport)
states © Airport Development Group, all rights reserved.
[Alice Springs](https://www.alicespringsairport.com.au/traveller/parking-transport/parking)
states © Alice Springs Airport. No open licence or commercial reuse grant
was identified. MIT covers the code only. See [source notes](references/source-notes.md).

Both airports’ robots.txt files exclude /search/ and leave the parking pages accessible.
