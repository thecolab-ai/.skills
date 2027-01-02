---
name: au-financial-services-licences
description: "Look up Australian financial services licensees by AFSL number, licensee name or published ABN/ACN. Return ASIC's weekly extract date, licence issue date and raw conditions. Excludes credit licences, representatives, personal advisers and authorisation advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Securities and Investments Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.gov.au/data/dataset/asic-afs-licensee"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian financial services licensees

Read the [ASIC AFS Licensee dataset](https://data.gov.au/data/dataset/asic-afs-licensee)
with `scripts/cli.py`. Each call downloads the weekly CSV (about 11 MB) once.

```bash
python3 skills/au-financial-services-licences/scripts/cli.py --afsl 234945 --json
python3 skills/au-financial-services-licences/scripts/cli.py --name westpac --limit 1
python3 skills/au-financial-services-licences/scripts/cli.py --identifier '12 004 044 937' --json
```

- Choose an exact licence number, case-insensitive name substring or the exact
  published organisation identifier. The combined identifier column can hold
  an ABN, ACN or ARBN. Preserve leading zeros. Only the value ASIC publishes
  can match. A miss leaves licence status unknown.
- Give the extract date, holder, AFSL number and issue date. Preserve conditions
  as published, including client categories and limitations. A missing field
  means unknown. Never infer authorisation for a specific activity or adviser.
  Licences can change after extraction. See [ASIC](https://asic.gov.au/online-services/search-asics-registers/)
  for register searches.
- `--json` returns `results` and `meta`. Give the matching total and indicate
  partial pages. Results sort by licence number as text. Use `next_offset`
  with `--offset` until null. Keep `--limit` (1–20, default 5) and query
  unchanged and confirm that the extract time still matches.

Credit the Australian Securities and Investments Commission under
[Creative Commons Attribution 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Link the licence and dataset and indicate filtering, field selection and date
normalisation. See [source notes](references/source-notes.md) for parsing details.
