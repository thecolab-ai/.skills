---
name: nt-population
description: "Look up annual population estimates for Australia's Northern Territory government service regions and health districts. Filter by area, age group, sex or Aboriginal status and preserve preliminary, revised or final labels. Excludes council populations, census counts and projections."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "government"
  thecolab.source_owner: "Health Statistics and Informatics, NT Health"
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
  thecolab.source_url: "https://data.nt.gov.au/dataset/nt-government-regions-1986-2025"
  thecolab.allowed_domains: "data.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT population estimates

Run from this directory with Python 3.10+ and network access.

```bash
python3 scripts/cli.py regions --year 2025
python3 scripts/cli.py districts --year 2024 --area 'Alice Springs' --age-group 65+ --json
python3 scripts/cli.py regions --year 2021 --area Barkly --sex female --group Aboriginal --age-group 0-4 --json
```

- Choose NT Government service regions (1986–2025) or NT Health districts (1971–2025). Match whole area names. Filters ignore case, accents, quotes and dash styles. Omit the area for the complete list. Greater Darwin region and Darwin district have different boundaries. Never combine both geographies.
- Optionally select sex (Male or Female), Aboriginal status (Aboriginal or Non-Aboriginal) and age in years. Choose five-year bands from 0-4 through 80-84, then 85+. The combined 65+ option includes all five older bands. Omitted filters include all published groups. Results sum the selected rounded estimates for each area in people. They can differ from other published totals.
- Report geography, year, filters, revision label, returned and total areas, dataset update date, source URL and UTC retrieval time. These are annual estimates. No local time of day is given. Preserve partial warnings. Incomplete area totals are withheld. A published zero remains zero.
- NT Health's [method report, page 2](https://data.nt.gov.au/dataset/2f31e368-9b1f-4bd3-993f-8e01bee5c578/resource/043868bc-98b6-498b-8990-76336478d1c2/download/comparing-ntg-region-and-health-district-population-estimates_dec2025-revised.pdf) flags instability in small groups and abrupt changes in region estimates. It describes regions as appropriate for service planning and excludes them from health statistical reporting.

Credit Health Statistics and Informatics, NT Health. [NTG service regions](https://data.nt.gov.au/dataset/nt-government-regions-1986-2025) are marked Creative Commons Attribution, version unspecified. [Health districts](https://data.nt.gov.au/dataset/population-estimates-for-health-districts-1971-to-2025) have no specified licence. Check permission for reuse of district data, including commercial use. See [source notes](references/source-notes.md).

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
