---
name: act-building-inspections
description: "Look up building and pest inspections in the Australian Capital Territory by suburb and street, or find ACT building and pest inspectors by company or inspector number. Includes inspection and preparation dates where published. No report contents, licence or compliance verdicts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Access Canberra"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/m74i-tmcb"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT building and pest inspections

Search Access Canberra's [inspection records](https://www.data.act.gov.au/d/m74i-tmcb) or its [inspector directory](https://www.data.act.gov.au/d/6a8v-5m2k). Return published entries, including repeats. Keep the two registers separate. A name match alone cannot establish identity.

```bash
python3 skills/act-building-inspections/scripts/cli.py --suburb Majura --address Sutton --json
python3 skills/act-building-inspections/scripts/cli.py --company 'Preferred Property'
```

- Use an exact suburb with an optional address fragment. The fragment may match several street numbers, units or streets. Check each published address. Text matching ignores case and repeated spaces. Typos, abbreviations, punctuation and missing suburbs may prevent a match.
- Quote the inspection type and both Canberra calendar dates as recorded. Flag `prepared_before_inspection` when true. A register row gives no findings, compliance assessment or proof of a property's condition.
- Alternatively use a company fragment or `--number` with an exact inspector number. The same number may appear more than once. Blank names are unknown. This directory omits contact details and gives no current licence determination.
- Include the source URL, snapshot (`latest_data`) and UTC retrieval time. JSON `meta` reports register rows, returned rows and paging completeness. Inspection queries include the suburb count before address filtering and the number of source rows without a suburb. A complete lookup covers only the requested published labels.
- Exit 2 indicates bad input or no match in a populated register. A verified empty register exits 0 with no results and status unknown. Exit 4 indicates blocked, 5 network failure and 6 an unverifiable snapshot. See [source notes](references/source-notes.md).

Credit Access Canberra and the ACT Government for these filtered and reformatted registers. Neither dataset specifies a licence in the API metadata. The [ACT copyright notice](https://www.act.gov.au/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including third-party content. Check rights for excluded material.

The ACT data portal’s robots.txt asks for one second between requests.
