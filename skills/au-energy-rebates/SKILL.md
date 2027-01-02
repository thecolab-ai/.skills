---
name: au-energy-rebates
description: "Find Australian energy rebates, concessions, loans and assistance by state or territory and keyword in the energy.gov.au directory. Returns program listings, summaries and official detail links. Does not verify eligibility, amounts or whether applications are open."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commonwealth of Australia"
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
  thecolab.source_url: "https://www.energy.gov.au/rebates"
  thecolab.allowed_domains: "www.energy.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian energy rebates and assistance

Run the Python 3 standard-library CLI with a state or territory code
(ACT, NSW, NT, QLD, SA, TAS, VIC or WA). It reads the full
[energy.gov.au directory](https://www.energy.gov.au/rebates) and includes
multi-state entries listing that location. An optional keyword matches
a phrase in the title, program or summary, ignoring case.

```bash
python3 skills/au-energy-rebates/scripts/cli.py WA --keyword "electricity account"
python3 skills/au-energy-rebates/scripts/cli.py NSW --keyword solar --json
```

- Report the title, locations, summary and detail link. The directory
  includes information services and programs other than cash rebates.
  Keep conditions and any dates in the source text.
- The listing page is undated. Give the UTC retrieval time, source URL
  and counts. Current terms, funding, open dates and individual
  eligibility remain unknown. The linked program owner administers the
  program. See [source notes](references/source-notes.md).

© Commonwealth of Australia 2026, by [energy.gov.au](https://www.energy.gov.au/rebates).
[Copyright notice](https://www.energy.gov.au/copyright) and
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) apply to Commonwealth
material unless otherwise noted. Excludes the Commonwealth Coat of Arms
and third-party material. Listings are filtered and reformatted. Fixtures
are excerpts with shortened markup. Retain attribution and indicate
changes when sharing. No government endorsement is implied.

Energy.gov.au robots.txt excludes /search/ and blocks named crawlers including GPTBot and ClaudeBot sitewide. Check permission before use.
