---
name: au-bin-calendars
description: "Check bin collection calendars for a full street address in Ku-ring-gai, Queanbeyan-Palerang, South Burnett or Redland, Australia. Returns weekly bin days and dated collections for a month. No bookings, collection guarantees or predictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "LoopedIn Councils for participating councils"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://apps.impactapps.com.au/ku-ring-gai/calendar"
  thecolab.allowed_domains: "apps.impactapps.com.au,loopedincouncils.com,ku-ring-gai.waste-info.com.au,qprc.waste-info.com.au,redland.waste-info.com.au,south-burnett.waste-info.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian council bin calendars

Use from this folder. The CLI sends the address to the selected council's
public LoopedIn calendar. Use only a location the user intends to look up.

```bash
python3 scripts/cli.py --council ku-ring-gai --address '5 Ray Street Turramurra'
python3 scripts/cli.py --council qprc --address '6 Rutledge Street Queanbeyan' --json
python3 scripts/cli.py --council redland --address '22 High Street Russell Island'
python3 scripts/cli.py --council south-burnett --address '69 Hart Street Blackbutt' --json
```

- Enter number, street name, full street type and suburb. Omit postcode
  and state. Only a single exact match in the suggestions is accepted.
  Keep unit numbers. If no match, check spelling in the calendar.
- The month defaults to the current local month. Use `--month YYYY-MM`
  for this year or next. Ku-ring-gai and Queanbeyan-Palerang (qprc)
  use Sydney time (AEST or AEDT). Redland and South Burnett use
  Brisbane time (AEST year-round).
- Quote weekly weekdays separately from explicit dates for each bin.
  The weekly rule start can be in the preceding year. It does not mean
  the next collection. Keep waste, recycle, organic and paper distinct.
  No extrapolation, bookings or special events. Do not infer eligibility
  or collection completion. If an exception is possible check the linked
  calendar. Preserve the service type, calendar month, source link and
  UTC retrieval time. The calendar lacks an update timestamp.

[LoopedIn Councils calendars](https://loopedincouncils.com/waste-collection-calendar/)
carry a copyright notice. No open licence found. Attribute the council and
provider. The LoopedIn Councils robots.txt allows its directory, while the waste-info.com.au hosts disallow automated access to all paths. Check permission before use.
See [source notes](references/source-notes.md) for all four sources.
