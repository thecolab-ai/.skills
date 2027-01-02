---
name: melbourne-jobs
description: "Look up City of Melbourne, Australia census jobs and business establishment counts by year, ANZSIC industry and business size for the municipality or a CLUE area such as Docklands. Preserves suppressed counts. No current vacancies or metro-wide labour estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "government"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/business-establishments-and-jobs-data-by-business-size-and-anzsic/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne jobs and businesses

Use the City of Melbourne Census of Land Use and Employment (CLUE) for historical
workplace counts inside the municipality. It covers jobs at establishments,
including multiple establishments of a business. It does not measure vacancies,
workers by residence or Greater Melbourne employment.

```sh
python3 scripts/cli.py city 2025 --industry mining
python3 scripts/cli.py areas 2025 --area Carlton --industry food --json
python3 scripts/cli.py areas 2025 --area Carlton --size large --json
```

- Supply a census year (2002–2025 when verified, Melbourne local years).
  `city` uses published municipality figures. `areas` lists small areas or
  accepts one exact CLUE label like `--area 'Melbourne (CBD)'`.
  Area and industry searches ignore case. Industry matches part of an ANZSIC name.
- Both commands accept `--json` and `--size` with `non-employing` (no jobs
  allocated), `small` (1–19 jobs), `medium` (20–199) or `large` (200+).
- Return the year, area, industry, size, establishment and job counts,
  source URL, attribution and UTC retrieval time. Report `total` matching
  groups and `unknown_job_counts`. Treat null jobs as withheld or unknown,
  even in the non-employing category. Preserve published zeros. Missing
  groups are unknown. Never reconstruct suppressed values or calculate
  city figures by adding up areas. See [source notes](references/source-notes.md).

City of Melbourne [small areas](https://data.melbourne.vic.gov.au/explore/dataset/business-establishments-and-jobs-data-by-business-size-and-anzsic/)
and [municipality](https://data.melbourne.vic.gov.au/explore/dataset/business-establishments-and-jobs-data-by-business-size-and-anzsic-in-municipality/)
data are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit
the City, link the licence and indicate changes. For the API, robots.txt disallows automated access to this path; check that your use is allowed.
