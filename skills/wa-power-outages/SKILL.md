---
name: wa-power-outages
description: "Check Western Power's public outage map in Western Australia by suburb. Lists visible outage events, affected customer counts, update times and estimated restoration times for personal non-commercial use. Does not confirm supply at an address or cover Horizon Power."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Western Power"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.westernpower.com.au/api/corp/outage/all-outages"
  thecolab.allowed_domains: "www.westernpower.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Western Power outage map

For personal, non-commercial enquiries about your own energy consumption,
use the Python 3 standard-library CLI. Check the [Western Power map](https://www.westernpower.com.au/outages/)
and quote the event update time and source alongside any estimate.

```bash
python3 skills/wa-power-outages/scripts/cli.py
python3 skills/wa-power-outages/scripts/cli.py --area Hillarys --json
```

Omit `--area` to see listed suburbs. Use an exact name ignoring case.
The example depends on an event still being listed. A missing match or
an empty feed means unknown. The map can include future events and
entries past their estimated end. It cannot confirm whether a home has
power or when service will return.

- Times are in AWST (UTC+08:00 year-round). `updated_at` is the event update,
  separate from UTC retrieval. There is no feed-wide timestamp. Flag old
  updates and elapsed estimates, even for apparently upcoming events.
- Customer counts apply across **all** listed areas for the event. Do not
  add them across events or present them as a suburb count.
- See [source notes](references/source-notes.md) for flags and coverage.

## Terms

[Western Power terms](https://www.westernpower.com.au/terms--conditions/)
limit permitted use to personal non-commercial use relating to your own
energy consumption. No repackaging, selling or provision for commercial use.
Retain copyright, trademark and disclaimer notices. Do not modify documents
or graphics. Other reproduction requires written permission except where
allowed by law. For some crawlers robots.txt disallows automated access to
this path; check that your use is allowed. No Western Power event data is
bundled.
