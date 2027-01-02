---
name: act-grants
description: "Search Australian Capital Territory government grants, scholarships and support by program, advertised status or audience. Returns listed benefits, who can apply and links. Directory only, no verified deadlines, eligibility assessment or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.act.gov.au/money-and-tax/grants-funding-and-incentives"
  thecolab.allowed_domains: "www.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT grants and support

Read the [ACT Government directory](https://www.act.gov.au/money-and-tax/grants-funding-and-incentives)
for grants, scholarships and other support available to Canberrans and organisations.

```sh
python3 scripts/cli.py --listed open --search "Disability Inclusion"
python3 scripts/cli.py --search "Allied Health Postgraduate" --json
```

The site sometimes refuses cloud requests with HTTP 403. Try a home connection.

Omit filters for the full directory. Choose `open`, `closed` or `ongoing` with
`--listed`. Search matches part of a program name, title, description, benefit,
type, audience, applicant wording or category, ignoring case. No application or eligibility assessment.

- Give the full status label and source link. Never rely on the directory for a
  closing date. In December 2026 the [Allied Health notice](https://www.act.gov.au/money-and-tax/grants-funding-and-incentives/scholarship-for-allied-health-postgraduate-study)
  gave 12 February 2027 while the directory showed 17 February. Confirm with the program.
- Dollar amounts are assumed AUD and times Canberra local (AEST or AEDT).
  Keep benefit and applicant wording together. Null means the directory omits the field.
- Report `latest_data` (directory page date), UTC retrieval time, returned count and
  total before filtering. The page date can predate individual updates. Include warnings
  and named omissions if partial. Programs in `meta.missing_descriptions`
  remain searchable by other fields, with null descriptions. A search may
  miss these programs. Repeated links and unreadable entries are
  withheld. One request reads the directory. Leave 20 seconds
  between requests in line with [robots.txt](https://www.act.gov.au/robots.txt).
- Exit 2 means invalid input or no match, 3 missing time zone, 4 blocked or rate
  limited, 5 fetch failure, 6 changed data or no verified match in partial results.

## Reuse

© Australian Capital Territory. [Copyright](https://www.act.gov.au/copyright) licenses
most content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Exclusions
include third-party content unless expressly licensed, separately marked material,
the Coat of Arms and other protected symbols and logos. Attribute the ACT and identify
changes. These results are filtered and reformatted. See [source notes](references/source-notes.md).
