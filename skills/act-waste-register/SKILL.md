---
name: act-waste-register
description: "Search Canberra, Australia ACT NoWaste facility licences and waste transporter registrations by business, identifier or waste category. Dated snapshots include expiry dates and can be overdue. Excludes drop-off acceptance, pricing and current licence validity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Access Canberra"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/fdzw-rncp"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT NoWaste register

Join Access Canberra's [licences and registrations](https://www.data.act.gov.au/d/fdzw-rncp) and [associated waste categories](https://www.data.act.gov.au/d/suvi-r8vx) by register number.

```bash
python3 skills/act-waste-register/scripts/cli.py --number R0322
python3 skills/act-waste-register/scripts/cli.py --name "Mitchell Transfer Station" --json
python3 skills/act-waste-register/scripts/cli.py --category televisions --kind facility --json
```

- Give both publication timestamps and the overdue warning first. These are fortnightly snapshots. At verification both were dated **24 November 2026** and overdue. Current registration, acceptance of a particular load and public access are unknown.
- Use one exact number or case-insensitive name or category fragment. Names search both business fields. Optionally add `--kind facility` for licences or `--kind transporter` for registrations. Category searches return only matching labels. Preserve the full wording, restrictions and hierarchy of each published category.
- No category rows means unknown. A blank label can also occur alongside named categories. Report both gaps, including the affected result’s `blank_category_rows`. Material searches cannot find missing labels. A match for a broad category cannot confirm a specific item.
- Give number, business, type and listed expiry (Canberra local date, Australia/Sydney). `past_expiry_date` compares that date with the day of retrieval. Include both sources, UTC retrieval time, matched and total counts. The JSON metadata reports paging and category coverage. Contacts and addresses are omitted.
- Invalid input, or no match in populated snapshots, exits 2. An empty register, or a category search when the category table is empty, exits 6, as the portal can serve empty tables for a time while it refreshes them. Missing zone data exits 3, access or network errors 4 or 5 and inconsistent editions or rows 6. See [source notes](references/source-notes.md).

Credit Access Canberra. Both datasets are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects fields, groups categories, formats dates and marks past dates and overdue snapshots.

The ACT data portal’s robots.txt asks for one second between requests.
