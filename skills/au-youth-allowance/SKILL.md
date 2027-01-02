---
name: au-youth-allowance
description: "Look up Australian Youth Allowance maximum fortnightly payments by age, children, partnership and living arrangements for students and apprentices or job seekers. Includes the separate higher student and apprentice rates. Excludes eligibility checks and personal estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-students-and-apprentices-you-can-get?context=43916"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Youth Allowance maximum rates

Use Python 3.10+ with time zone data. Run from this skill directory.
Each call reads one Services Australia page. Follow [robots.txt](https://www.servicesaustralia.gov.au/robots.txt)
and allow at least 10 seconds between requests.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --group jobseeker
python3 scripts/cli.py --group higher --json
```

The default `--group student` includes Australian Apprentices.
The [job seeker schedule](https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-job-seekers-you-can-get?context=43921)
is for Youth Allowance and excludes JobSeeker Payment. Use `--json` with any group.

Use `--group higher` only for the separate [Other rates table](https://www.servicesaustralia.gov.au/how-much-youth-allowance-for-students-and-apprentices-you-can-get?context=43916#otherrates).
It has additional conditions around long term income support or English language study.
Always include the conditions link and state that the table has no effective date.
`latest_data` is omitted for this group. Keep the page revision separate.

Quote the full condition with the maximum in AUD per fortnight. Vertical bars separate
paragraphs and list items in the carer row. Show the table date (`latest_data`) when available,
page revision, source URL and retrieval time (UTC). Include any warning about prior or upcoming rates.
Income, assets and parental
means tests may apply. Do not infer eligibility or estimate an individual's payment.
If `partial` is true, report the skipped rows and missing conditions as unknown.
Counts refer to the selected table only.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
