---
name: nsw-lord-howe-freight
description: "Read the NSW Island Trader freight schedule from Port Macquarie to Lord Howe Island by voyage, including return dates. Look up cargo cutoffs, delivery hours and site limits. No live tracking, booking or passenger service."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Birdon Island Trader"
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
  thecolab.source_url: "https://www.islandtrader.com.au/schedule/"
  thecolab.allowed_domains: "www.islandtrader.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Island Trader freight to Lord Howe Island

Read Birdon’s [voyage schedule](https://www.islandtrader.com.au/schedule/) and
[Port Macquarie delivery windows](https://www.islandtrader.com.au/deliveries-to-island-trader/).
Run from this directory. Refresh voyage IDs as the schedule changes.

```bash
python3 scripts/cli.py sailings --json
python3 scripts/cli.py sailings --voyage B221
python3 scripts/cli.py cutoffs --json
```

- `sailings` includes past and future entries. Use the exact voyage
  number for one row, ignoring case, quotes, spaces and dashes. ETD is the estimated departure
  from Port Macquarie (Australia/Sydney). ETA and return departure
  are local Lord Howe Island dates (Australia/Lord_Howe). Both observe
  daylight saving. The last column is departure from the island.
- `etd_date_passed` compares dates in Port Macquarie. It cannot
  confirm an actual sailing. Include the holiday warning. No clock
  times for voyages, passenger service, bookings or live tracking.
- `cutoffs` reads general departure-week hours in Port Macquarie local time.
  Quote the narrower goods delivery window and outside-hours arrangement
  from `goods_delivery_note` with the general delivery hours.
  Include `site_limits` and `site_map_url` when asked about delivery
  vehicle limits or the site map. The CLI does not open the map.
  Preserve the freezer cargo cutoff and storage paragraph together.
  Their acceptance windows may disagree. Never assume a cutoff for a voyage.
- Cite the returned URL, page modification (`latest_data`), UTC retrieval
  and listed and returned counts. Each command reads one unpaged page.
  Report any `meta.skipped_count` and `meta.skipped` (voyage IDs or row positions).
  The listed count includes skipped rows. A lookup without a verified match
  on an incomplete schedule exits 6.

© Birdon. Its [terms](https://www.islandtrader.com.au/terms/) cover consignment
and carriage. No open licence was identified. Check permission for reuse.
See [source notes](references/source-notes.md).
