---
name: qld-wave-buoys
description: "Check the latest reported wave height, wave periods, direction and sea surface temperature at Queensland, Australia coastal monitoring buoys. Search by site or site number. Preliminary observations only, excludes forecasts, tides and safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Queensland Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://apps.des.qld.gov.au/data-sets/waves/wave-7dayopdata.csv"
  thecolab.allowed_domains: "apps.des.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland wave buoy observations

From the skill folder, list the latest report for every site in the file
or filter locally by exact name or site number, ignoring case. Numbers
can include letters. Quote names containing spaces.

```bash
python3 scripts/cli.py latest
python3 scripts/cli.py latest --site Mooloolaba --json
```

- Quote the site, observation time, units and [Queensland Government source](https://www.data.qld.gov.au/dataset/coastal-data-system-near-real-time-wave-data).
  These are preliminary measurements that can contain anomalies. Do not infer safety.
- Times use Queensland AEST (UTC+10 all year). Report `stale` records as dated
  observations only. An observation older than three hours is flagged and
  an entire file issued over three hours ago is rejected. This is a client
  threshold. Retrieval time is separate, in UTC.
- Heights are in metres, periods in seconds and approximate sea surface
  temperature in °C. Direction is where peak waves come **from**, in degrees
  relative to true north. See [field definitions](references/source-notes.md).
- Null fields listed under `missing` are unknown. No earlier value is substituted.
  `file_sites` counts distinct site numbers present in one CSV. Coverage may
  change and absent sites have no implied readings.
- The [download](https://apps.des.qld.gov.au/data-sets/waves/wave-7dayopdata.csv)
  and the trimmed test extract are © State of Queensland,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects
  records, renames fields, marks missing values and adds time offsets.
  For named AI crawlers including GPTBot and ClaudeBot, robots.txt disallows
  automated access to this path; check that your use is allowed.
