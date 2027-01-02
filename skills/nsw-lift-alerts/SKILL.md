---
name: nsw-lift-alerts
description: "Read NSW lift and escalator alerts for a station or stop in Australia, including access notices, affected stops and source validity times for personal trip planning. No live equipment checks or journey planning."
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

# NSW lift and escalator alerts

Use for personal trip planning only.
[Transport for NSW website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
limit use to personal trip planning, uses permitted by law or separate
written agreement. TfNSW retains copyright, prohibits commercial use
and does not license this site under Creative Commons.

Run from the skill folder with Python 3.10+, network access and system time
zone data. The [TfNSW alerts page](https://transportnsw.info/alerts)
publishes infrastructure notices for affected stops. Fetch a fresh copy.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --stop "Pennant Hills"
python3 scripts/cli.py --stop 213820 --json
```

Omit the filter for the full listing. Match a literal part of the stop
name, ignoring case, or the exact stop ID. A clean search miss exits 2. If the listing is
partial and no readable match remains, report unknown with the skipped
notices (exit 6). The example stops can disappear from the list.
TfNSW sometimes returns an empty feed between full listings. The CLI
retries once. A second empty feed leaves notice coverage unknown (exit 5).

Quote each notice separately with affected stops, access details, source
link, last modification and all validity periods. Times use Australia/Sydney
with daylight saving. Retrieval uses UTC. Include future or expired periods
as labelled by their dates. Report null ends as unknown. TfNSW sometimes
supplies a far-future date such as 2500, retained in `source_end`.
Never infer a reopening date, equipment status or accessible journey.
`latest_data` is the newest modification among matches. Disclose partial
coverage and any skipped rows. See [source notes](references/source-notes.md).
