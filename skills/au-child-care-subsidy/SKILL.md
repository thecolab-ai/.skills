---
name: au-child-care-subsidy
description: "Look up Australian Child Care Subsidy (CCS) income bands, second and younger child rates and hourly rate caps by care type and school age. No fee calculator or personal eligibility assessment."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Australian Government Department of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.education.gov.au/early-childhood/providers/child-care-subsidy"
  thecolab.allowed_domains: "www.education.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Child Care Subsidy rates

Run from this directory with Python 3.10+ and system time zone data.
One public GET, no login or cache.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --table caps
```

Omit `--table` for all three schedules. Use `standard` for the general
family income bands, `younger` for second and younger children and
`caps` for hourly caps by care type and school age. All support JSON.
The full labels `CCS rates`, `Rates for second and younger children` and
`Hourly rate caps` also work without a year.

Quote the full income ranges and taper text. Include the conditions in
`meta.younger_conditions` for higher rates. Amounts are AUD. The CCS
percentage applies to the lower of the hourly fee and applicable cap.
In Home Care is capped per family. Never infer eligibility, hours,
actual charges, gap fees or a family's subsidy.

Report the [Department of Education source](https://www.education.gov.au/early-childhood/providers/child-care-subsidy),
financial year, page modification date (`latest_data`), UTC retrieval time
and returned count out of the three schedules' 13 expected rows. The
year label alone does not establish an exact commencement day.
If `partial` is true, name each skipped table, income row or care type as
unknown. Row numbers start at one below the heading. Never fill gaps
between income bands. Exit 6 means the requested data could not be verified.

© Commonwealth of Australia. The Department's [copyright terms](https://www.education.gov.au/using-site/copyright)
apply CC BY 4.0 except where indicated, excluding third-party content,
the logo, Commonwealth Coat of Arms, trade marks, images and photographs.
Output and fixtures are trimmed and reformatted extracts.
See [source notes](references/source-notes.md).
