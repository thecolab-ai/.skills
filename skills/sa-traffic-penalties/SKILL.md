---
name: sa-traffic-penalties
description: "Look up South Australian traffic expiation fees, road train speeding bands, demerit points, legislation and novice driver penalties by offence on My Licence. Selected offences only. No individual determinations or court penalty schedules."
license: MIT
compatibility: "Requires Python 3.10+, IANA data for Australia/Adelaide and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "transport"
  thecolab.source_owner: "Government of South Australia, My Licence"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://mylicence.sa.gov.au/roadrules/offences-and-penalties"
  thecolab.allowed_domains: "mylicence.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian traffic penalties

Run in the skill directory to read the four dated summary tables on [My Licence](https://mylicence.sa.gov.au/roadrules/offences-and-penalties).

```bash
python3 scripts/cli.py speeding
python3 scripts/cli.py all --search 'mobile phone' --json
python3 scripts/cli.py novice --search 'plate' --json
```

Choose `general`, `speeding`, `corporate`, `novice` or `all`. Search matches a case-insensitive substring in the offence, type or legislation. Use the section for speeding bands. The page lists selected offences only. A complete retrieval covers the summary and excludes the separate detailed drink and drug driving tables.

**Quote the source as a summary only.** Keep the warning, notes, section, legislation, full offence text, AUD fees, points, effective date (South Australia), URL and UTC retrieval time together. The [SA Police schedule](https://www.police.sa.gov.au/__data/assets/pdf_file/0007/370573/PD320A-Expiable-Offences-and-Fees-Traffic.pdf) differed on learner and P1 phone use and road train speeding in December 2026. Only the main levy note specifies an under-18 amount. Actual liability is unknown. Never calculate a total, decide applicability or give legal advice.

The road train column applies only to the speeding table. Blank cells and dashes are unspecified. A null expiation fee with `court_imposed` means the table says a court sets the penalty. Report any partial coverage and named omissions. A search miss does not establish that an offence carries no penalty.

The site credits the Government of South Australia under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute My Licence and identify changes. Its [disclaimer](https://mylicence.sa.gov.au/disclaimer) calls for independent verification. See [source notes](references/source-notes.md).

My Licence’s robots.txt excludes search, media, scripts and hazard perception test paths from crawling. This lookup reads the summary page.
