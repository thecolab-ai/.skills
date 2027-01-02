---
name: au-teqsa
description: "Look up an Australian higher education provider by TEQSA provider URL or slug. Returns registration wording, category, provider ID, trading names, ABN, CRICOS code, head office address and website where listed. Excludes name search, courses and regulatory decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Tertiary Education Quality and Standards Agency"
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
  thecolab.source_url: "https://www.teqsa.gov.au/national-register"
  thecolab.allowed_domains: "www.teqsa.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TEQSA provider details

Use a [National Register](https://www.teqsa.gov.au/national-register) provider
link or its exact slug after `/provider/`. Run from this skill folder.

```bash
python3 scripts/cli.py monash-university --json
python3 scripts/cli.py https://www.teqsa.gov.au/provider/australian-national-university --json
python3 scripts/cli.py carnegie-mellon-university
```

- Return the provider name and ID with the complete registration status.
  TEQSA [keeps historical entries and pending renewals](https://www.teqsa.gov.au/national-register/about-national-register).
  A listing alone does not establish current registration.
- Keep the trading names as one source field. Null means unknown.
  The head office address and website are as listed, even for historical entries.
  Dates in the status are Australian calendar dates (DD/MM/YYYY).
  They describe registration events. Page currency is unknown and retrieval is UTC.
- One record per provider URL. Check the linked page for courses, conditions
  and decisions. Don't infer course accreditation, eligibility or an absence
  of conditions from this result.

Credit the Tertiary Education Quality and Standards Agency. Its
[copyright notice](https://www.teqsa.gov.au/copyright) specifies CC BY 3.0
Australia except the Commonwealth Coat of Arms and where otherwise noted.
The skill extracts selected fields and normalises spacing.

For the National Register **search** path, robots.txt disallows automated access to this path; check that your use is allowed.
The CLI reads only the separate `/provider/` pages.
See [source notes](references/source-notes.md).
