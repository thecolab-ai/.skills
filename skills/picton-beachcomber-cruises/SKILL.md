---
name: picton-beachcomber-cruises
description: "Check New Zealand Beachcomber Cruises starting prices from Picton for the Mail Boat, Queen Charlotte Track transfers, Ship Cove, Great Track and Pack Pass, scenic cruises and walking packages. Adult, child and infant fares only. No bookings, schedules or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.place: "picton"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Beachcomber Cruises"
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
  thecolab.source_url: "https://www.beachcombercruises.co.nz/about/cruise-and-walk-prices"
  thecolab.allowed_domains: "www.beachcombercruises.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Picton cruises and track transfers

Read Beachcomber Cruises’ [Cruise and Walk Prices](https://www.beachcombercruises.co.nz/about/cruise-and-walk-prices).
Use a case-insensitive substring of a product or group name. Omit it for
both lists. Both modes support `--json`.

```bash
python3 skills/picton-beachcomber-cruises/scripts/cli.py "Mail Boat"
python3 skills/picton-beachcomber-cruises/scripts/cli.py "Ship Cove" --json
```

- Report indicative **starting prices in NZD** with the age labels and
  product link. Keep one-way trips, passes and return cruises distinct.
  `N/A` means no published price for that cell. Only `Free` means free.
  Final pricing depends on booking. No departures or capacity are checked.
- `meta.total` counts products on the single price page. `returned` counts
  matches. `latest_data` is the overall website publication timestamp in
  UTC. The operator gives no usable validity dates for these rates.
  Retrieval is UTC. Neither time confirms a price is still available.
- © Beachcomber Cruises, all rights reserved. The operator’s
  [terms and conditions](https://www.beachcombercruises.co.nz/terms-conditions)
  allow changes to prices and departures. No open licence was found.
  Check permission for commercial use or redistribution.
  See `references/source-notes.md` for display and coverage checks.
