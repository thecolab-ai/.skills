---
name: nsw-service-alerts
description: "Read NSW public transport service changes, stop closures and trackwork notices in Australia by route number or place for personal trip planning. Includes affected lines, stops and validity periods. No live arrival or cancellation guarantees."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://transportnsw.info/alerts"
  thecolab.allowed_domains: "transportnsw.info"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public transport service alerts

Use for personal trip planning only.
[Transport for NSW website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
limit use to personal trip planning, uses permitted by law or separate
written agreement. TfNSW retains copyright, prohibits commercial use
and does not license this site under Creative Commons.

Run from the skill folder with Python 3.10+, network access and system time
zone data. Read the line and stop notices in the [public alerts index](https://transportnsw.info/alerts).
Use `nsw-lift-alerts` for equipment outages.

```sh
python3 scripts/cli.py --route T1 --json
python3 scripts/cli.py --text Willoughby
python3 scripts/cli.py --json
```

- Match the exact route label supplied by TfNSW. Some train labels are
  words. A route number can refer to several operators or networks.
  Check the affected line names and operators in JSON. A match returns
  the entire notice including all lines attached by the source.
- Text matches a literal fragment of the title, details, line or stop name.
  Both filters ignore case and can be combined. With neither filter, get
  all listed service notices. The total includes separately counted
  infrastructure alerts. An empty stop list or null details means the
  source did not supply those details.
- Give the title, details, notice URL, modification time and all validity
  periods. Notices can be old or future-dated. Validity timestamps use
  Australia/Sydney with daylight saving. Preserve any other local times
  stated in the notice. Null end means unknown. Far-future end dates
  remain in `source_end`. Retrieval uses UTC. `latest_data` is the newest
  modification among matches.
- Report skipped entries and partial coverage. A clean search miss exits 2.
  If unreadable notices might conceal a match and none remain, exit 6.
  Service conditions remain unknown on a search miss.
  See [source notes](references/source-notes.md).
