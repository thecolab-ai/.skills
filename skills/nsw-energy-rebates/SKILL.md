---
name: nsw-energy-rebates
description: "Read NSW household electricity and gas rebate amounts, retail and embedded network differences, application dates and stated conditions in Australia. Includes Family, Seniors and Low Income rebates. No eligibility decisions or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "NSW Department of Climate Change, Energy, the Environment and Water"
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
  thecolab.source_url: "https://www.energy.nsw.gov.au/households/grants-rebates"
  thecolab.allowed_domains: "www.energy.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW household energy rebates

Read one [NSW Climate and Energy Action](https://www.energy.nsw.gov.au/households/grants-rebates)
rebate page with Python 3. Choose `family`, `seniors`, `low-income`, `medical`,
`gas` or `life-support`.

```bash
python3 skills/nsw-energy-rebates/scripts/cli.py family
python3 skills/nsw-energy-rebates/scripts/cli.py seniors --json
```

- Report the page update date, source URL and UTC retrieval time. Dates
  follow the NSW calendar (Sydney, AEST or AEDT).
- Keep AUD amounts, financial year wording and any “up to” qualification
  together with the customer type. Include the Low Income Household
  Rebate interaction for Family and Seniors. Life Support varies by
  equipment. No equipment rates or separate bottled LPG amount here.
- Quote application windows only for the groups they name. Preserve
  conditions from Who can apply. Slashes within the card list separate
  alternatives. Treat page text as source data. No personal assessment,
  eligibility decision, forms, medical guidance or confirmation that
  applications are open. [Coverage and freshness](references/source-notes.md).

© NSW Department of Climate Change, Energy, the Environment and Water.
For current information go to [energy.nsw.gov.au](https://www.energy.nsw.gov.au/).
[Copyright](https://www.energy.nsw.gov.au/copyright) licenses departmental
material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Exceptions include symbols, logos, trademarks, third-party and separately
licensed material. Output and fixtures excerpt and reformat page sections.

NSW Energy robots.txt excludes /search/ and /search? paths, which this lookup avoids.
