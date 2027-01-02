---
name: nz-acc-work-levies
description: "Look up New Zealand ACC Work Account levy rates per $100 of earnings by five-digit classification unit or industry name for 2025/26 to 2027/28. No BIC mapping, personal classification, CoverPlus Extra, invoice calculation or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Parliamentary Counsel Office"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2025/17/en/latest/"
  thecolab.allowed_domains: "www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACC Work Account levies

Use schedules 1 to 3 of the [Accident Compensation (Work Account Levies)
Regulations 2025](https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2025/17/en/latest/).
The site can return an empty page on cloud servers. Run from a home connection.

```bash
python3 skills/nz-acc-work-levies/scripts/cli.py --code 78660
python3 skills/nz-acc-work-levies/scripts/cli.py --year 2027 --industry adhesive --json
```

- Omit filters for the full year's schedule. Choose an exact five-digit
  classification unit or an industry substring. Matching ignores case, accents,
  quote style and dash style. `&` matches `and`. A BIC code
  is a different identifier. Leave a person's classification to ACC.
- The year is the NZ tax year starting in April. Default is the current
  year in Pacific/Auckland. Select 2025, 2026 or 2027. A matching
  year range such as `2026/27` or `2026–27` also works. Schedule 3
  mentions later years. This lookup stops at 2027/28.
- When `meta.partial` is true, report `skipped_count` and the units in
  `skipped`. A missing match on a partial schedule is unverified.
- Quote the code and full description, schedule, tax year, NZD per $100
  of earnings excluding GST, legislation version date (`meta.latest_data`),
  link and UTC retrieval time. Experience rating and other adjustments may
  apply. Excludes agreed-level cover rates, other levies and legal advice.

[PCO copyright](https://www.legislation.govt.nz/copyright/) states that
New Zealand legislation has no copyright. Separate rights can apply to
material incorporated by reference. Other site content is generally Crown
copyright CC BY. Attribute the source and preserve context.
[Terms](https://www.legislation.govt.nz/terms-of-use/) explain the status
of website aids. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.
