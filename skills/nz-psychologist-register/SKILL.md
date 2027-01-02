---
name: nz-psychologist-register
description: "Check a New Zealand psychologist by exact surname or registration number on the NZ Psychologists Board register. Returns the published status, visible practising certificate (APC) dates, scopes and whether conditions are listed. No disciplinary history or practice eligibility verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand Psychologists Board"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://psychologistsboard.org.nz/search-register/"
  thecolab.allowed_domains: "psychologistsboard.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Psychologists Board register

Use the [public register](https://psychologistsboard.org.nz/search-register/)
for an individual registration check. Run from this skill directory.

~~~bash
python3 scripts/cli.py --surname Hill --json
python3 scripts/cli.py --surname Stone
~~~

Use one exact displayed surname (ignoring case, accents, apostrophes and dash style) or
--number with the registration number in NN-NNNNN format. Each search reads
the public page once and filters its embedded table in memory. All exact
matches on that page are returned. The site gives no independent count.
A shared surname cannot establish identity. Avoid bulk queries.

- Cite the Board, URL and UTC retrieval time. The Board gives no register
  update date. Registration and practising certificate dates are NZ calendar
  dates. checked_nz is the lookup date. Registration date is historical.
- Quote the displayed practising status. APC dates are null when the
  register displays N/A. A listed condition flag only indicates whether
  the Board shows text for that scope. Open the register for the full
  wording, qualifications and other information. Do not infer eligibility.
- The Board says that practitioners with certificates under review or
  blocked from issue may be temporarily absent. A missing result cannot
  establish a person's registration or practising status.
- Exit 2 covers invalid inputs and no exact match, 4 blocked or rate limited,
  5 unavailable and 6 changed or inconsistent data including conflicting
  APC dates. Confirm current details with the Board.

The [register footer](https://psychologistsboard.org.nz/search-register/)
states NZPB copyright. No open licence or commercial reuse grant was
identified. Credit the Board and check permission before reuse. No register
records are bundled. See [source notes](references/source-notes.md).
