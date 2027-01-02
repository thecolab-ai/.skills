---
name: nsw-drug-warnings
description: "Search NSW Health public drug warnings in New South Wales, Australia, by title or year. Returns publication and update dates and original alert links. No product identification, safety assessment or clinical guidance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "NSW Ministry of Health"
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
  thecolab.source_url: "https://www.health.nsw.gov.au/aod/public-drug-alerts/Pages/default.aspx"
  thecolab.allowed_domains: "www.health.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public drug warnings

Read [NSW Health's public warnings](https://www.health.nsw.gov.au/aod/public-drug-alerts/Pages/default.aspx)
from the repository root. This site refuses some cloud servers. Run it from
a home connection if blocked.

```sh
python3 skills/nsw-drug-warnings/scripts/cli.py --json
python3 skills/nsw-drug-warnings/scripts/cli.py --year 2025 --find MDMA
```

- Default to the published index year. Flag an index behind Sydney’s current year. Use `--year` for one
  linked archive from 2019 onward. `--find` matches a case-insensitive
  substring of the listed title. Repeated titles may be separate warnings.
- Quote the title, issued and updated dates, direct warning link, annual
  index and UTC retrieval time. Null means no update date was shown.
  The page's own date can predate entries. Use each warning's dates.
- For a partial list, give the skipped count and titles. The latest date
  covers readable entries only. An unmatched search then fails verification.
- These are published warnings only. The lookup cannot identify substances
  or establish current circulation, risk or safety. No match gives no
  assurance of safety. Follow the individual link for the full warning.

© State of New South Wales NSW Ministry of Health. For current information
go to [NSW Health](https://www.health.nsw.gov.au/). The [copyright notice](https://www.health.nsw.gov.au/pages/copyright.aspx)
specifies CC BY 4.0 with exceptions for symbols, logos, trade marks,
third-party material and other stated conditions. It also asks for formal
permission beyond personal, in-house or non-commercial use. Credit the
Ministry and identify extracts. See [source notes](references/source-notes.md).
