---
name: qld-magnetic-island-fares
description: "Look up Magnetic Island Ferries walk-on prices between Townsville and Nelly Bay in Queensland, Australia. One-way, return, family and ten-trip MultiPass fares including Island Resident rates. Excludes SeaLink, vehicles, travel-date quotes and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Magnetic Island Ferries"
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
  thecolab.source_url: "https://magneticislandferries.com.au/walk-on-passenger-pricing/"
  thecolab.allowed_domains: "magneticislandferries.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Magnetic Island Ferries walk-on prices

Use this for the vehicle ferry operator's published **foot passenger** fares between
Townsville and Nelly Bay, Queensland. Check which operator the traveller means.
SeaLink runs a separate service.

```bash
python3 skills/qld-magnetic-island-fares/scripts/cli.py ticket --json
python3 skills/qld-magnetic-island-fares/scripts/cli.py multipass --json
python3 skills/qld-magnetic-island-fares/scripts/cli.py
```

Quote AUD, the full passenger label including ages or family size, and the ticket
direction. A MultiPass covers ten walk-on trips. Its total and per-trip amount
are separately published. Preserve rounding. The resident column requires verified
Magnetic Island residency and applies only to passes among the fares shown here.

Include the [pricing page](https://magneticislandferries.com.au/walk-on-passenger-pricing/),
its UTC modification time and the UTC retrieval time. Effective dates are unknown.
Queensland uses AEST (UTC+10). Reduced and high season pricing are mentioned on the
page. Applicability to a specific trip is unknown. No vehicle fares, parking rates,
discount calculations, quotes, availability or bookings.

© Magnetic Island Ferries. The [terms](https://magneticislandferries.com.au/terms-and-conditions/)
cover bookings and carriage. No open licence identified. Limit reuse to necessary
price facts and credit the operator. [Source notes](references/source-notes.md).
