---
name: qld-heritage-register
description: "Search the Queensland Heritage Register export in Australia by place name, alternate name, suburb or QHR number. Returns published addresses and entry dates. The historical export omits later changes and cannot confirm current listing status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Queensland Government, Environment, Tourism, Science and Innovation"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/the-queensland-heritage-register"
  thecolab.allowed_domains: "www.data.qld.gov.au,data.des.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Heritage Register export

Use for historical State Heritage research. **Current status is unknown.**
The [open data export](https://www.data.qld.gov.au/dataset/the-queensland-heritage-register)
lags the [register](https://qhr.detsi.qld.gov.au/). It excludes local lists
and does not establish boundaries, current protections or permission to enter.

Run from the skill folder. Each lookup downloads the whole XML (about 28 MB).

```bash
python3 scripts/cli.py --suburb Kingaroy --json
python3 scripts/cli.py --name "Jubilee Bridge" --json
```

Use at least one filter. Combine an exact six-digit `--number`, exact
`--suburb` and a substring of the published name or alternate names with
`--name`. Text matches ignore case. Results include all matching places.
`source_count` covers the export and `total_matches` covers this search.

Lead with the historical coverage warning. Quote `meta.latest_data` (export
update month), `newest_entry_date` (latest recorded listing date in the file)
and each requested place's entry date separately. Null addresses or suburbs
are unknown. No result cannot rule out a listing. Cite the XML URL and UTC
retrieval time. Dates are Queensland calendar dates (AEST, UTC+10).

Credit State of Queensland, Environment, Tourism, Science and Innovation,
The Queensland Heritage Register, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
This skill selects, filters and renames fields. See [source notes](references/source-notes.md).
