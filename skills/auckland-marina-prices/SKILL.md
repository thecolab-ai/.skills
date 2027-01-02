---
name: auckland-marina-prices
description: "Look up published Auckland berth rental rates at Gulf Harbour and Bayswater marinas in New Zealand. Daily, overnight and long stay rates by printed length and berth type. No other marinas, dry storage, live vacancies or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Gulf Harbour Marina and Bayswater Marina"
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
  thecolab.source_url: "https://gulfharbourmarina.co.nz/rates/"
  thecolab.allowed_domains: "gulfharbourmarina.co.nz,www.bayswater.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland marina berth prices

Read one marina's published berth rental tables from this directory.

```sh
python3 scripts/cli.py gulf --json
python3 scripts/cli.py gulf --table multi
python3 scripts/cli.py bayswater --table long --json
python3 scripts/cli.py bayswater --table overnight
```

Full names such as `"Gulf Harbour Marina"` and table labels such as
`"Multi–hull"` or `"Long term rates"` also work.

- [Gulf Harbour](https://gulfharbourmarina.co.nz/rates/) has `mono` and
  `multi` tables. Both columns give daily rates. Keep the final row’s
  **per metre per day** unit. Inclusive vessel length includes attachments.
  The published short and long terms both cover day 14. The feet labels
  include inconsistencies. Leave both measures as printed.
- [Bayswater](https://www.bayswater.co.nz/berths/berth-rental) has `long`
  and `overnight` tables. Distinguish Breakwater, Cat and unqualified rows.
  A 30-day price is a separate printed column. The seven-day minimum can
  overlap the one-to-seven-night band. Preserve power units and dates,
  live-aboard, insurance, EWOF, approval and commercial conditions. Do not infer eligibility or the total bill
  from the published rates.

Omit the table filter for all berth rows at that marina. No vessel fitting,
term selection, conversions, berth vacancies, requests or payments. Other
marinas, licences, dry storage and boatyard services are outside scope.

JSON `results` retains source labels and price strings. Include `meta.conditions`
and `meta.warnings` with rates. `latest_data` is the schedule’s effective
date in Pacific/Auckland. `retrieved_at` is UTC. NZD is assumed. The source
URL, GST wording, matched and listed row counts and paging flag accompany
each lookup. Report `meta.skipped_count` and `meta.skipped` on partial
pages. Rates over a year old are flagged and may be stale.

## Terms

© Gulf Harbour Marina. Its [terms of use](https://gulfharbourmarina.co.nz/terms-of-use/)
disclaim guarantees of accuracy, completeness or timeliness. Information may
change without notice. © Bayswater Marina. Its [rate page](https://www.bayswater.co.nz/berths/berth-rental)
says rentals are subject to availability and written confirmation or approval.
No open licence was found for either source. See [source notes](references/source-notes.md).
