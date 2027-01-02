---
name: act-waiting-times
description: "Check Canberra Health Services waiting times and queues in the Australian Capital Territory, Australia. Returns emergency department estimates and separate walk-in centre averages for non-critical patients, with update times. No personal estimates, triage, recommendations or appointments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "health"
  thecolab.source_owner: "Canberra Health Services"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.canberrahealthservices.act.gov.au/before%2C-during-and-after-your-care/coming-to-the-emergency-department/before-you-arrive/emergency-department-waiting-times"
  thecolab.allowed_domains: "www.canberrahealthservices.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra waiting times

Run from the skill folder with Python 3.10+ and Australia/Sydney time zone data.
Each invocation reads one public Canberra Health Services listing.

```bash
python3 scripts/cli.py --service ED
python3 scripts/cli.py --name Belconnen --json
```

Omit filters for all seven facilities. `--name` matches part of a name,
ignoring case. `--service` accepts `ED` or `WIC`. Report the facility,
`updated_at`, number waiting, wait in hours and minutes, and its measure.

- **Emergency departments** show the expected wait within which four out
  of five non-critical patients are seen.
- **Walk-in centres** show the average for non-critical patients over the
  previous two hours. A zero queue can coexist with a non-zero average.
- Keep the [publisher's guidance](https://www.canberrahealthservices.act.gov.au/before,-during-and-after-your-care/coming-to-the-emergency-department/before-you-arrive/emergency-department-waiting-times)
  with the answer. Critical and urgent cases take priority. In a
  life-threatening emergency call Triple Zero (000). Do not predict a
  personal wait, rank facilities or suggest where or when to seek care.

Times use Canberra local time (AEST or AEDT), with retrieval in UTC.
`published_hours` gives the normal schedule. It cannot confirm admissions.
`reading_state` distinguishes reported, unavailable, stale and outside
published hours. Use only reported values. Others are null, with
`meta.partial` true. `latest_data` is the newest reported update among
matches. Each centre has its own timestamp.

The landing page and data listing can refuse cloud connections. Both worked
from a home connection. If blocked, run there. robots.txt disallows automated access to this path; check that your use is allowed.
Allow 20 seconds between requests.

© Australian Capital Territory. Credit the Australian Capital Territory
Government and identify the selected and reformatted fields. The
[copyright notice](https://www.canberrahealthservices.act.gov.au/copyright)
specifies CC BY 4.0 with exceptions for ACT symbols and trademarks,
third-party material and separately licensed content.

See [source notes](references/source-notes.md) for checks and examples of
how to interpret missing values.
