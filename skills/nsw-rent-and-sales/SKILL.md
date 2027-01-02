---
name: nsw-rent-and-sales
description: "Find median weekly rent for new bonds or median sale prices by NSW local government area or statewide in Australia. Includes published counts, dwelling types and suppressed values. No individual transactions or asking prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Communities and Justice"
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
  thecolab.source_url: "https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/housing-rent-and-sales/rent-and-sales-report.html"
  thecolab.allowed_domains: "dcj.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW rent and sales by council area

Read the latest [Rent and Sales Report](https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/housing-rent-and-sales/rent-and-sales-report.html)
from the skill folder. Use a local government area (LGA) or `NSW` for the published
statewide rows. Names can include City of, Council, City Council or LGA.
A suburb or postcode may not be an LGA name.

```bash
python3 scripts/cli.py rent Newcastle --json
python3 scripts/cli.py sales "Armidale Regional" --json
python3 scripts/cli.py rent NSW --json
```

Return the quarter ending `meta.latest_data` with each answer. The rent and
sales quarters differ. `page_updated` dates the report page in NSW, where
Australia/Sydney time applies. Cite the workbook URL and UTC retrieval time.

- Rent medians are **AUD per week** for new private market bonds. Counts
  are new bonds lodged. Report dwelling type and bedrooms. The source
  excludes records with incomplete addresses that cannot be geocoded.
- Sales medians are **thousands of AUD**. Counts are properties sold.
  Keep Total, Strata and Non Strata separate.
- First and third quartiles and the sales mean use the median units.
  Quote quarterly and annual changes as published percentage strings.
  A blank change is unknown and a dash is unavailable. Rent
  `total_bonds_held` is separate from the count of new bonds lodged.
- Keep the source markers. A count of `s` means 30 or fewer. A dash means
  10 or fewer with the median withheld (null). An absent category is unknown.
  Never infer hidden counts. Use the published Total row, avoiding sums of
  overlapping categories. `lga_count` covers the statewide table and
  `returned` counts all matching category rows.

When `meta.complete` is false, report `meta.skipped` and
`meta.skipped_records` with the partial answer. Never infer missing values.

Credit State of New South Wales through the Department of Communities and
Justice, Rent and Sales Report, with the update date. Tables are selected
and reformatted. The [copyright notice](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise stated. Exceptions include state emblems, trademarks, third-party
material and personal information. Do not imply endorsement.
See [source notes](references/source-notes.md).

DCJ robots.txt permits the report pages and workbook downloads.
