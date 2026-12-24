---
name: brisbane-road-occupancies
description: "Look up Brisbane City Council planned temporary road occupancies in Queensland, Australia. Find lane closures, works and event records by suburb, primary or cross street and published date range, including directions, times and certificates. Excludes real-time traffic and route advice."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/planned-temporary-road-occupancies"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane planned road occupancies

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --suburb Albion
python3 scripts/cli.py --road Cavendish --json
```

- Combine an exact suburb, a road name fragment and `--covering-date YYYY-MM-DD`
  as needed. Text matches ignore case. Road searches include both cross
  streets. Check `matched_fields` before naming the affected road.
- The date filter tests whether a date falls between the listed start and
  end dates inclusive. It **does not** expand schedules. A weekend listing
  can match a weekday within the range. Preserve the period, dates and
  times together, including overnight finishes. All times are Brisbane
  AEST (UTC+10 year round).
- Quote the primary road, cross streets, suburb, direction, closure type,
  job description and certificate. Records describe plans. Live status
  is unknown. A missing match gives no assurance a road is open.
- No filters returns the full current export. `meta.total_count` counts
  matches and `meta.dataset_count` counts source rows. Report the council
  processing time (`latest_data`), retrieval time and source link.
  See [source notes](references/source-notes.md).

[Planned temporary road occupancies](https://data.brisbane.qld.gov.au/explore/dataset/planned-temporary-road-occupancies/),
© Brisbane City Council 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI excludes contacts, filters records and sorts by start date.
robots.txt disallows automated access to this path; check that your use is allowed.
