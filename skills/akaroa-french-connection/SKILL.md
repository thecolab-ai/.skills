---
name: akaroa-french-connection
description: "Look up Akaroa French Connection bus stop times between Christchurch and Akaroa, New Zealand, with the pickup notice, booking requirement and adult return fare. No seat availability or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Akaroa French Connection"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.akaroabus.co.nz/tours"
  thecolab.allowed_domains: "www.akaroabus.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Akaroa French Connection

Read the [daily tour timetable](https://www.akaroabus.co.nz/tours) and [headline return fare and pickup update](https://www.akaroabus.co.nz/) together.

```sh
python3 scripts/cli.py to-akaroa
python3 scripts/cli.py to-christchurch --json
python3 scripts/cli.py to-akaroa --stop "Barry’s Bay" --json
```

- Optional `--stop` matches part of a name in the selected direction. It accepts both listed spellings of Halswell and Duvauchelle, with flexible quotes, dashes and macrons. Preserve the printed stop name. Report any skipped stops from `meta.scope` with `meta.skipped_count` and `meta.skipped`.
- Keep `meta.scenic_stops` and `meta.scenic_note` separate from timed pickups. The operator mentions cheese tastings on the afternoon return.
- Report stop names and times in order, together with `meta.conditions`. A stop requires a booking for that departure or arrival. The Christchurch headline can be later than the first scheduled stop. Use the rows for stop-specific times and keep the headline separate.
- Keep the dated pickup notice with the Akaroa stop. Opposite directions use different spellings for Halswell and Duvauchelle. Retain the operator's wording. No geocoding or guaranteed connections.
- Times assumed local Pacific/Auckland. The pickup notice date applies only to that notice. Timetable and fare validity dates are unknown. JSON gives both URLs, UTC retrieval time and the selected stop count. No paging.
- [Terms and conditions](https://www.akaroabus.co.nz/terms-and-conditions) state prices are NZD including GST, timetables are indicative and both may change without notice. The headline price is for an adult return. No other fares, availability, service confirmation or booking.

© Akaroa French Connection per the [site footer](https://www.akaroabus.co.nz/). No open licence or commercial reuse grant identified. Attribute the operator and check permission before reuse. See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
