---
name: au-drinking-water-record
description: "Look up historical Australian drinking water measurements by community, state and year in ANU's Australian Drinking Water Record. Covers hardness, fluoride, pH, turbidity, sodium and iron. Non-commercial research only. No current advisories, address mapping or safety assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian National University"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://auswaterquality.org/interactive-dashboard"
  thecolab.allowed_domains: "auswaterquality.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Drinking Water Record

For non-commercial use under the [ANU dashboard disclaimer](https://auswaterquality.org/interactive-dashboard).
The Australian National University compiles data from public reports. It generally
permits non-commercial use, including reproduction and distribution, with
acknowledgement, proper ANU citation and compliance with the full disclaimer.
Include the returned `meta.citation` and the dashboard link when reporting results.

From this directory, supply a state or territory abbreviation, the chart year,
one of hardness, fluoride, ph, turbidity, sodium or iron, and a community name fragment.

```bash
python3 scripts/cli.py VIC 2024 fluoride "Aireys Inlet" --json
python3 scripts/cli.py WA 2024 hardness Dwellingup
python3 scripts/cli.py NSW 2024 ph Ashford --json
```

- Report the matched community names, year, units and coverage. Search uses
  case-insensitive substrings of chart labels. Communities may be supply zones.
  This cannot identify the supply at an address.
- `meta.latest_data` is the year label on returned records. An empty chart
  gives only `meta.requested_year` for the year. Annual periods and methods
  vary by supplier. Do not assign exact start or end dates. Retrieval is UTC.
- Results show published minimum, average, maximum and 95th percentile when
  supplied. Null means unknown. Hardness, fluoride, sodium and iron use mg/L, turbidity uses
  NTU and pH is unitless. Always retain the returned unit label.
- Keep `operating_average` separate from `average`. Report `sample_count` and
  `sampling_frequency` when supplied. If `partial`, give `skipped_count` and
  the affected records from `skipped`. An entry with `fields` identifies
  omitted optional fields on a retained record. Other entries are skipped rows.
  A partial chart cannot prove absence.
- When `ambiguous_name` is true, the chart has multiple records under one
  community name. Keep each `record_id` and its values separate. The chart
  does not explain which applies to a particular address.
- Historical coverage varies. No match means no matching chart record.
  These data do not establish current water quality or safety.

See [source notes](references/source-notes.md) for parsing and verification.

A verified empty listing exits 0. No observations listed. Coverage and water quality are unknown.
