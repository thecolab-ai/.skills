---
name: au-state-accounts
description: "Australian state economic growth from the ABS annual State Accounts. Look up gross state product (GSP), GSP per capita and real gross state income growth by state or territory alongside Australia. Latest financial year only, no dollar levels or quarterly estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/national-accounts/australian-national-accounts-state-accounts/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian State Accounts

Run from this skill folder to look up annual percentage changes in the
latest ABS financial year.

```sh
python3 scripts/cli.py --state NT
python3 scripts/cli.py --state VIC --json
python3 scripts/cli.py --json
```

- Choose NSW, VIC, QLD, SA, WA, TAS, NT, ACT or AU for the national column.
  Omit the filter for the whole table. There is one page. JSON metadata
  reports both the returned and total area counts.
- For economic growth, quote gross state product in chain volume terms.
  Keep current price GSP growth separate. The per capita volume measure
  uses ABS population estimates and projections. Real gross state income
  is an economy-wide measure, distinct from household income.
- State the financial year, chain volume reference year, source URL and
  release date. Retrieval time is UTC. Report possible staleness when
  `possibly_stale` is true in Australia/Sydney. The next release can be
  unknown. Figures may be revised. See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
