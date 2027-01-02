---
name: tas-bruny-island-fares
description: "Check Bruny Island ferry visitor return fares in Tasmania, Australia. Compare listed Regular and Saver amounts for passengers, vehicles, towing, concessions and vehicles over 3 m wide. No resident rates, fare selection, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "transport"
  thecolab.source_owner: "Island Connections Bruny Island"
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
  thecolab.source_url: "https://www.islandconnections.com.au/bruny-island/ferry-information/bruny-island-ferry-fares/"
  thecolab.allowed_domains: "www.islandconnections.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bruny Island ferry visitor fares

Read one [Island Connections fare table](https://www.islandconnections.com.au/bruny-island/ferry-information/bruny-island-ferry-fares/).
Choose `visitor` for standard categories including towing, `concessions`
for Australian Commonwealth listings or `wide` for vehicles over 3.0 m wide.

```bash
python3 skills/tas-bruny-island-fares/scripts/cli.py visitor
python3 skills/tas-bruny-island-fares/scripts/cli.py concessions --json
python3 skills/tas-bruny-island-fares/scripts/cli.py wide --json
```

- Quote the category, size limits and all three return price headings.
  Dollar amounts are assumed AUD. Include the ticket booth and pre-purchase
  conditions. Never select a fare, infer an exact boundary, decide concession
  eligibility or assume Saver availability.
- `meta.latest_data` is the visitor structure start date. Quote the source
  and UTC retrieval time. Periods use Tasmania local dates (AEST or AEDT).
  The site describes a return to off-peak rates in May 2027. The displayed
  table only specifies Regular amounts through April 2027.
- Counts include every row in the selected table on one unpaged page.
  Exit 2 means invalid input, 3 missing time zone data, 4 blocked or rate
  limited, 5 network failure and 6 changed or expired tables.

[Conditions of carriage](https://www.islandconnections.com.au/tasmania-terms-conditions/)
apply. © 2026 Journey Beyond. All rights reserved. No commercial reuse
permission found. [robots.txt](https://www.islandconnections.com.au/robots.txt)
signals `search=yes,ai-train=no,use=reference`. For named crawlers including
GPTBot, robots.txt disallows automated access to this path; check that
your use is allowed. See [source notes](references/source-notes.md).
