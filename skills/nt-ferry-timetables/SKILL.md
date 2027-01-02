---
name: nt-ferry-timetables
description: "Read Northern Territory ferry timetables in Australia for Darwin (Cullen Bay), Mandorah, Groote Eylandt, Bickerton Island and Numbulwar. Standard departures and day labels only. No dated sailing confirmation, Tiwi departures, fares or bookings."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Island Connections Northern Territory"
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
  thecolab.source_url: "https://www.islandconnections.com.au/darwin/ferry-information/timetable/"
  thecolab.allowed_domains: "www.islandconnections.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory ferry timetables

Run from the skill folder with Python 3.10+ and network access.

```sh
python3 scripts/cli.py mandorah --from "Cullen Bay"
python3 scripts/cli.py mandorah --json
python3 scripts/cli.py groote --json
```

Use the optional departure port name. Darwin and Darwin (Cullen Bay)
select Cullen Bay. Groote and Bickerton select Groote Eylandt and
Bickerton Island respectively. Matching ignores case, accents, quotes and dash style.

- [Mandorah](https://www.islandconnections.com.au/darwin/ferry-information/timetable/)
  lists separate departures from Cullen Bay and Mandorah on each row.
  Arrival and destination fields are null. The operator's crossing duration,
  when given in `conditions`, does not establish an arrival time.
  Keep the weekday asterisk and
  late-night day label. The page leaves the asterisk and the calendar
  date of the midnight departure unclear.
- [Groote Eylandt](https://www.islandconnections.com.au/groote-eylandt/ferry-information/timetable/)
  lists legs between Groote Eylandt, Bickerton Island and Numbulwar. Keep
  each printed day group and all conditions including weekend, public holiday
  and weather restrictions. The tables do not map day groups to weekdays.
  Never infer a connection or a date-specific service.

Times are local ACST (Australia/Darwin, UTC+09:30 year-round). Cite the
page URL, page modification timestamp with its original offset and UTC
retrieval time. The timetable effective date is unknown. Report any
staleness warning, skipped rows and partial coverage. Counts distinguish
source rows and returned departures. No live running status or bookings.

© Journey Beyond. All rights reserved. No open licence found. Island
Connections [NT conditions](https://www.islandconnections.com.au/northern-territory-terms-conditions/)
say timetables and services can change without notice.
[robots.txt](https://www.islandconnections.com.au/robots.txt) allows general
access, disallows several named crawlers including GPTBot and signals
search=yes and ai-train=no. Check that your use is allowed.
See [source notes](references/source-notes.md).
