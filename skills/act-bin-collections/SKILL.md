---
name: act-bin-collections
description: "Look up household bin collection dates by suburb in Canberra, ACT, Australia. Returns general waste, recycling, green waste and FOGO calendar entries for this month or next, including split suburbs. Excludes individual addresses, missed collections and booking services."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Government City Services"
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
  thecolab.source_url: "https://www.cityservices.act.gov.au/recycling-and-waste/bins"
  thecolab.allowed_domains: "www.cityservices.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT household bin collections

Run from the skill folder with Python 3.10+ and Australia/Sydney time zone
data. Each invocation reads the [City Services household bin calendar](https://www.cityservices.act.gov.au/recycling-and-waste/bins)
once. Leave at least 20 seconds between requests per the site's crawl delay.
The site can refuse cloud connections. Run from a home connection if blocked.

```bash
python3 scripts/cli.py Lyneham --json
python3 scripts/cli.py Charnwood
python3 scripts/cli.py Bruce --next-month
```

Use a full suburb name, ignoring case. For Lyneham or Dunlop the suburb
alone returns both zones with their published boundary descriptions.
Append North or South to select one only if the zone is known. Quote
multiword names. The calendar covers individual household bins. Shared
bins and individual address eligibility are outside its scope.

Report the zone, collection date, bin labels, page notices and source.
FOGO means food organics and garden organics. Each date has its own bin
list. Green waste or FOGO can fall on a different day from general waste.

The default is the full current month in Canberra (AEST or AEDT).
`past` marks dates before today. For upcoming dates, exclude past entries
and flag today separately. Actual completion is unknown. Use
`--next-month` if a bin has no dates left this month. Never extrapolate
from weekdays or previous collections. If a notice conflicts with the
calendar, present both and leave the actual date unknown.

© ACT Government. The [copyright notice](https://www.cityservices.act.gov.au/copyright)
permits downloading, displaying, printing and copying material in unaltered
form for personal use or non-commercial use within your organisation.
Other copying, adaptation, publication, distribution and commercial use
require permission. See [source notes](references/source-notes.md).
