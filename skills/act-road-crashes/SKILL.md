---
name: act-road-crashes
description: "Count reported ACT road crashes in Australia by Canberra suburb or rural division and year. Includes severity by crash type, road surface, weather, lighting and intersection or midblock records. AFP Crash Report Form records only, no casualty counts or live incidents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Roads ACT, City and Environment Directorate"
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
  thecolab.source_url: "https://www.data.act.gov.au/Transport/ACT-Road-Crash-Data/6jn4-m8rx"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT road crashes by suburb and year

Use a calendar year within the publisher's stated range. Run from this folder.

```bash
python3 scripts/cli.py 2025 --suburb Belconnen
python3 scripts/cli.py 2023 --suburb Braddon --json
python3 scripts/cli.py 2015 --suburb "Majura rural" --json
python3 scripts/cli.py 2015 --suburb "Majura (Rural)" --exact-label --json
python3 scripts/cli.py 2025 --json
```

- **Report partial coverage every time.** Only police or public reports via
  the AFP Crash Report Form appear. Other channels are excluded. Road
  locations are indicative. The records can change at annual review.
- Use the suburb name or include “rural” for a rural division. Matching
  ignores case, accents, quotes and dash styles. Rural label variants are
  combined. Check `suburb_labels` for the published names and counts.
  Add `--exact-label` with `--suburb` for breakdowns of one published
  label, keeping the same case, accent and punctuation handling.
  Omit the filter for all ACT records, including rows without a suburb.
  A missing group or unmatched suburb is unknown. Report `meta.year_missing_suburb`.
- Counts are crashes. Fatal and injury labels describe severity per crash.
  No counts of people killed or injured. Each `by_type` entry includes its
  own `by_severity`. Road, weather, lighting, intersection and midblock
  breakdowns each cover the same crashes. Do not add them together or
  assume every crash outside an intersection is marked midblock.
- Report the requested year in Canberra calendar dates (AEST or AEDT).
  `latest_data` is the register update in UTC. It can cover dates outside
  the stated range. Include retrieval time and the full year record count.
  `paging_complete` concerns the download only. Report `meta.skipped` and
  `meta.skipped_ids` when present. Counts exclude those records.

Credit [Roads ACT, City and Environment Directorate](https://www.data.act.gov.au/Transport/ACT-Road-Crash-Data/6jn4-m8rx)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data is filtered and grouped. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
