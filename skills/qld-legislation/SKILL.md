---
name: qld-legislation
description: "Search Queensland, Australia's recent legislation feeds for new bills, Acts and subordinate legislation as made, and updated in-force versions. Returns published dates and version links. Excludes complete history, current parliamentary stages and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Office of the Queensland Parliamentary Counsel"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.legislation.qld.gov.au/"
  thecolab.allowed_domains: "www.legislation.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Recent Queensland legislation

Read one of the Queensland Legislation website's public What's New feeds
with Python 3.10+ and no key.

```bash
python3 skills/qld-legislation/scripts/cli.py recent bills --json
python3 skills/qld-legislation/scripts/cli.py recent as-made
python3 skills/qld-legislation/scripts/cli.py recent in-force --title "Fire Safety" --json
```

- `bills` lists recently published bills with links to the first version.
- `as-made` lists new Acts and subordinate legislation as made.
- `in-force` lists recent publications of in-force versions. Preserve
  `version_date` from the linked version separately from `published`.
  Either date may precede the retrieval date by months.

Use `--title` for a case-insensitive substring in any feed. The feed
does not establish the passage of a bill, commencement of a provision
or current law. Give the linked version and publication date. Do not infer
a year from the identifier. For Commonwealth titles use au-legislation.

`--json` returns `meta` and `results` via `scripts/provenance.py`. Quote the
number matched, total feed entries, any warnings and feed date range.
`latest_data` is the Atom update timestamp. Queensland uses AEST (UTC+10)
all year. Retrieval is UTC. `paging_complete` covers the one feed only.
A miss cannot exclude older publications. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

[Copyright](https://www.legislation.qld.gov.au/copyright) permits commercial
reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
excluding the government coat of arms, logos, trade marks, third-party IP
and separately licensed material. Credit the State of Queensland and include
`meta.attribution` with these reformatted results. The
[robots file](https://www.legislation.qld.gov.au/robots.txt) disallows
GPTBot and other named bots across the site. Check that your use is allowed.
