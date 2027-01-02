---
name: christchurch-metro-fares
description: "Read Greater Christchurch, New Zealand Metro bus and Diamond Harbour ferry fares, free travel groups and daily or weekly Motu Move caps. Look up announced changes separately. No trip totals, eligibility decisions or Timaru fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Metro Christchurch"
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
  thecolab.source_url: "https://www.metroinfo.co.nz/payments-and-fares/fares/"
  thecolab.allowed_domains: "www.metroinfo.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Metro Fares

Read [Greater Christchurch Metro fares](https://www.metroinfo.co.nz/payments-and-fares/fares/)
from this directory. Both commands support `--json`.

```bash
python3 scripts/cli.py current
python3 scripts/cli.py announced --json
```

- `current` reads the listed bus and ferry fares and Motu Move daily and
  weekly caps. Keep the table, group, payment notes, free travel rules,
  cap conditions, `concession_notes` and any change notice together. The fares
  page has no overall update date. Each group counts once per table.
- `announced` follows a dated fare change link on that page. Report its
  published date and planned start separately. These are planned fares.
  Keep the airport, zone and SuperGold notes. Report `transfer_notes`
  separately using the dates in the text. Future caps and actual
  implementation are unknown. Never carry current caps into a new period.
- Report `partial` results with `skipped_count` and the names in `skipped`.
  Never fill a gap with another group’s fare or cap.
- Include the source URL, Metro Christchurch attribution, NZD, local dates
  and times (Pacific/Auckland) and UTC retrieval time. No trip totals,
  concession decisions, card data, fare payments or Timaru services.
  If a linked transition date has arrived, check Metro directly.

[Metro copyright](https://www.metroinfo.co.nz/copyright-2/) limits use
to personal, informational and non-commercial purposes unless Metro gives
written permission. See [source notes](references/source-notes.md).
