---
name: gisborne-rural-transfer-stations
description: "Check Gisborne District rural transfer stations in Tairāwhiti, New Zealand. Find township addresses, holiday closures, extra summer hours, load limits, sticker outlets and recommended blue and pink rubbish sticker prices. Excludes the city weighbridge, kerbside pickup and live opening status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.source_url: "https://www.gdc.govt.nz/services/recycling-and-rubbish/transfer-stations"
  thecolab.allowed_domains: "www.gdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne rural transfer stations

Read the rural tables on the [district transfer stations page](https://www.gdc.govt.nz/services/recycling-and-rubbish/transfer-stations#rural).
Run from this directory. Filter by part of a township name or listed
sticker retailer. Both filters must match when combined. Matching ignores case,
accents and quotes and treats dashes as spaces. Omit both filters for all rural stations.

```bash
python3 scripts/cli.py --station Tokomaru
python3 scripts/cli.py --station Waiapu --json
python3 scripts/cli.py --retailer "Hicks Bay" --json
```

- Give the address, full hours including closures and extra summer
  sessions, restrictions and sticker retailers together. The seasonal
  periods omit years. Keep ambiguous wording in `unclear_times` and
  leave those times unknown. No live opening or retailer stock check.
- Report the recommended NZD prices and load schedule with their units
  and exceptions. Site limits may exclude some district load types.
  Use `conditions` for visitor access and half-sticker rules. Treat
  questions in `missing_conditions` as unanswered. Retailer
  listings associate shops with stations and do not establish exclusivity.
  Stations do not accept cash or sell stickers. No cost calculation,
  city disposal charges, kerbside rules or payment service.
- Quote the source, page modification timestamp (`latest_data`),
  UTC retrieval and matches out of the one-page total. Note any
  skipped stations. Times are local to Pacific/Auckland.
[Council terms](https://www.gdc.govt.nz/terms-and-conditions) allow
personal non-commercial or internal business use. Informational reproduction
must be accurate, acknowledge Gisborne District Council copyright and avoid
misleading or derogatory use. No selling or commercial exploitation.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.

Council robots.txt excludes search and system paths. This lookup reads the published page directly.
