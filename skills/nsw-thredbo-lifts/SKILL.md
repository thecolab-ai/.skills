---
name: nsw-thredbo-lifts
description: "Check Thredbo Resort in New South Wales, Australia for published lift, mountain bike trail, walking trail and village facility status, hours and report times. Seasonal boards vary. Excludes planned closures, snow forecasts and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "thredbo"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Thredbo Resort"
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
  thecolab.source_url: "https://www.thredbo.com.au/conditions/lifts-trails/"
  thecolab.allowed_domains: "www.thredbo.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Thredbo lifts and trails

Read the public resort report from this skill directory. Python needs an
IANA time zone database with Australia/Sydney.

```bash
python3 scripts/cli.py --name Cruiser
python3 scripts/cli.py --name Paparazzi
python3 scripts/cli.py --section "Walking Trails" --json
```

Omit filters for the full set of status boards. Use a case-insensitive
name substring or full section heading, or combine both. Sections and
names vary seasonally. No match means unknown. A named lift may have
separate scenic and mountain bike entries.

- Quote each row's section, name, update time, all status labels, tooltips
  and access notes together. A hold can coexist with a closure or standby.
  “Tomorrow” is relative to the report date. Posted hours alone cannot
  establish current operation or safety.
- Update times and operating hours use NSW local time (Australia/Sydney,
  AEST or AEDT). The CLI rejects reports older than 24 hours. Even newer
  listings can change. Check the [resort page](https://www.thredbo.com.au/conditions/lifts-trails/)
  for updates and planned closures, which are outside this lookup.
- `meta.latest_data` is the newest section timestamp. `listed` counts all
  status entries on one page and `returned` counts matches. Retrieval is UTC.

[Thredbo terms and conditions](https://www.thredbo.com.au/terms-conditions/)
cover resort products and services. No open licence for report content
was found. Attribute Thredbo Resort and link the report. See
[source notes](references/source-notes.md) for parsing and verification.
