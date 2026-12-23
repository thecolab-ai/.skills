---
name: northland-shipping
description: "Check Northport's Whangārei Harbour shipping schedule in New Zealand. Search ships listed in port or expected, including Marsden Point and Portland calls, for printed ETA, pilot time, ETD, berth, cargo and ports. No live tracking, departed ships or confirmed time zone."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Northport Ltd"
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
  thecolab.source_url: "https://northport.co.nz/inportpage/allshippingmovements"
  thecolab.allowed_domains: "northport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland shipping

Run from the skill folder. [Northport's All Harbour Vessels schedule](https://northport.co.nz/inportpage/allshippingmovements)
covers Whangārei Harbour, including Marsden Point, Channel facilities and
Portland. Omit filters for the full listing. Example calls can leave the
schedule.

```bash
python3 scripts/cli.py --section in-port
python3 scripts/cli.py --section expected --json
python3 scripts/cli.py --vessel "Aotearoa Chief" --json
python3 scripts/cli.py --eta-date 2026-12-30 --json
```

- Combine the section, case-insensitive vessel name fragment and printed
  ETA date filters. Each result is one call. A vessel can appear more than
  once. Keep the In Port or Expected Shipping label from the operator.
  Neither confirms actual position. Departed vessels are outside scope.
- ETA and ETD are estimated arrival and departure. POB means pilot on
  board. Report date and 24-hour time as shown. **The displayed times
  have no stated zone.** The HTML marks the same clock values with Z
  (UTC). Port-local interpretation is unconfirmed. Keep `meta.warnings`,
  avoid conversions and do not infer delays.
- Blank optional cells are null. `meta.total` counts matches and `listed`
  counts all calls. `latest_data` is the latest listed departure date
  across both sections. Page update time is unknown. Retrieval is UTC.
  No match or incomplete data cannot establish that the harbour is empty.

Northport Ltd links its service terms from the [customers page](https://northport.co.nz/customers).
No public reuse licence for shipping listings was identified. Check
permission before redistribution. The MIT licence covers the skill code.
See [source notes](references/source-notes.md).
