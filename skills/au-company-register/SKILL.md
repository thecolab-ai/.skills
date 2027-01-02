---
name: au-company-register
description: "Look up Australian companies by ACN, ABN or exact company name in ASIC's weekly register extract. Returns current and historical names, status codes, registration and deregistration dates. Excludes business names, GST status, directors and real-time checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Securities and Investments Commission"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/7b8656f9-606d-4337-af29-66b89b2eeefb"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Company Register

Run `scripts/cli.py` with exactly one identifier. Keep leading zeros. Spaces in
numbers are optional. Supply the entire company name including its legal suffix.
The CLI uppercases the name and matches the published Company Name field exactly.

```bash
python3 skills/au-company-register/scripts/cli.py --acn '000 014 675' --json
python3 skills/au-company-register/scripts/cli.py --abn '49 004 028 077' --json
python3 skills/au-company-register/scripts/cli.py --name "BHP Group Limited"
```

## Reading a result

- Cite the Australian Securities and Investments Commission (ASIC) and give the
  weekly extract date. ASIC schedules updates on Tuesdays. DataStore can lag
  during refresh. Use [ASIC Connect](https://connectonline.asic.gov.au/) for current information.
- Report the status code as supplied. `Current Name Indicator` of `Y` marks
  the current name. A historical name row may reference the current name and
  when that current name began. Leave nulls unknown. For other names attached
  to a matching company, repeat with its nine-digit ACN.
- The [extract](https://data.gov.au/data/dataset/asic-companies) includes
  registered companies, limited deregistration history (past year per the
  [help file](https://data.gov.au/data/dataset/7b8656f9-606d-4337-af29-66b89b2eeefb/resource/9430b6b2-b28c-4b1a-a58a-a88b54912853/download/company-dataset-help-file.pdf))
  and historical names. A miss leaves registration unknown. An ABN here does
  not establish ABN or GST registration.

## Coverage and provenance

See [source notes](references/source-notes.md) for resource selection and paging.

`--json` returns `results` and `meta`. Dates are ISO calendar dates when supplied.
Missing dates and the ABN placeholder `0` appear as null.
`latest_data` is the extract's as-at minute (zone unspecified).
`retrieved_at` is UTC. `total` counts matching name rows, which can include
several for one ACN. `source_url` links to the first DataStore page.
The CLI checks the package's completeness flag, exact total and each page
(up to five pages of 100). It errors for incomplete data, extracts over ten
days old, no exact match, blocked requests or changed required fields.

ASIC publishes the dataset under [Creative Commons Attribution 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit ASIC and link the dataset and licence. The CLI selects fields and
normalises dates. The offline example contains trimmed ASIC DataStore records.
