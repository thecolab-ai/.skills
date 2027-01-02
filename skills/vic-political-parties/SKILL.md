---
name: vic-political-parties
description: "Look up registered political parties in Victoria, Australia by name, abbreviation or acronym. Shows VEC first registration and re-registration dates. Excludes officer details, federal registrations and former parties."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "government"
  thecolab.source_owner: "Victorian Electoral Commission"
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
  thecolab.source_url: "https://www.vec.vic.gov.au/candidates-and-parties/registered-political-parties/currently-registered-parties"
  thecolab.allowed_domains: "www.vec.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian registered political parties

Use the [VEC register](https://www.vec.vic.gov.au/candidates-and-parties/registered-political-parties/currently-registered-parties)
for Victoria's state parties. Give consecutive whole words from a name,
abbreviated name or acronym. Case and punctuation are ignored. Omit
the argument for the whole register.

```bash
python3 skills/vic-political-parties/scripts/cli.py "Sustainable Australia"
python3 skills/vic-political-parties/scripts/cli.py ON --json
python3 skills/vic-political-parties/scripts/cli.py --json
```

Report all matches with their full published names. Former names in
parentheses can also match. Distinguish abbreviated names from acronyms.
A missing field is unknown. A search miss cannot establish deregistration.
Federal registration, registration history beyond the displayed dates,
officers, addresses and logos are outside coverage.

Quote the register URL, page modification date, UTC retrieval time and
any skipped positions or warnings. The total counts source rows. Page dates
older than 90 days are flagged stale and current registration is unknown.

© Victorian Electoral Commission. [VEC legal notice](https://www.vec.vic.gov.au/legal)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for images, photographs, videos, branding and third-party material. Keep
that credit and identify changes. Fields are selected, spacing normalised
and dates converted to ISO. See [source notes](references/source-notes.md).
