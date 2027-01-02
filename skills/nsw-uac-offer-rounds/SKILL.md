---
name: nsw-uac-offer-rounds
description: "Check undergraduate UAC offer rounds in NSW and the ACT, Australia. Find Sydney dates and times to apply and pay, upload PDF documents and change preferences, plus when offers come out. Excludes international and postgraduate schedules, individual offers and course participation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,act"
  thecolab.category: "education"
  thecolab.source_owner: "Universities Admissions Centre (NSW & ACT)"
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
  thecolab.source_url: "https://uac.edu.au/current-applicants/undergraduate-applications-and-offers"
  thecolab.allowed_domains: "uac.edu.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# UAC undergraduate offer rounds

Read [UAC's undergraduate application and offer dates](https://uac.edu.au/current-applicants/undergraduate-applications-and-offers)
from this directory with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --round "January Round 1"
python3 scripts/cli.py --round December --json
python3 scripts/cli.py --round March
python3 scripts/cli.py --json
```

Use an English month, abbreviation or round label, ignoring case. A trailing
year selects the offer release year, as in `Jan R1 2027`. `Main Offer Round`
matches the round explicitly labelled that way. The year also works with
this name and with the complete annotated label. Omit the filter to see
the whole published cycle, including past rounds. Retain the published
restriction on preference changes when the notice includes it.

- Report the cycle (`latest_data`), complete round label, apply and pay
  deadline, PDF upload deadline, preference change deadline and offer
  release time. Give all four in Sydney time (AEST or AEDT, with UTC
  offset). The semester one final application marker refers to the first
  deadline in the marked row.
- Include the source URL, UTC retrieval time, matched and total counts,
  and any skipped rows when partial. Skipped rows can prevent a verified match.
  Deadlines can differ for particular courses and institutions. These
  dates do not confirm participation, vacancies, eligibility or an offer.
  Excludes international, postgraduate and scheme-specific schedules.
- Exit 2 means invalid input or a verified miss, 3 missing time zone data,
  4 blocked, 5 unavailable and 6 changed data. Past schedules carry a warning.

© UAC and contributing institutions. [Website terms](https://uac.edu.au/about/privacy-legal)
require written permission for reproduction, including commercial reuse,
except as permitted under the Copyright Act or the specified conditions
for secondary schools and participating institutions. MIT covers the
code. See [source notes](references/source-notes.md).

A filter miss with skipped rounds exits 6. A verified miss exits 2.
