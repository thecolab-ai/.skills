---
name: nz-teacher-fees
description: "Look up New Zealand teacher registration, practising certificate renewal, Limited Authority to Teach (LAT), overseas applicant, review and late fees. Returns the Teaching Council’s GST-inclusive charges with its government funding statements. No personal eligibility or balance calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Teaching Council of Aotearoa New Zealand"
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
  thecolab.source_url: "https://teachingcouncil.nz/en/maintain-my-practising-certificate/role-requirements-and-responsibilities/fees-and-levy-information"
  thecolab.allowed_domains: "teachingcouncil.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Teacher fees and levy in New Zealand

Read both [Teaching Council tables](https://teachingcouncil.nz/en/maintain-my-practising-certificate/role-requirements-and-responsibilities/fees-and-levy-information)
before reporting a fee. The listed charge and the amount a teacher pays can differ.

```bash
python3 skills/nz-teacher-fees/scripts/cli.py --json
python3 skills/nz-teacher-fees/scripts/cli.py --search LAT --json
python3 skills/nz-teacher-fees/scripts/cli.py --search '2-year LAT' --json
python3 skills/nz-teacher-fees/scripts/cli.py --search overseas --json
```

Search a charge label by case-insensitive fragment. LAT matches the Limited
Authority to Teach durations only. You can also use `renewal`, `ITE graduate`,
`review fee` or a LAT duration in words or digits. Omit the filter for the full list.

- Quote the charge in NZD including GST, table number, and matching
  `table_one_funding` or `table_two_funding` wording from `meta`.
  Preserve the practising certificate issue, expiry and renewal conditions.
  The date range applies to table one. Table two has no separate period heading.
- Include the source URL and UTC retrieval time. Dates are NZ calendar dates.
  No page update time is given. The script checks the live funding period and
  warns when it has expired. Both tables appear on one page. `total` counts verified
  charges including each LAT duration, and `returned` counts matches.
  Report `skipped_count` and `skipped` when `partial` is true.
- This excludes historical balance adjustments and individual accounts. Do
  not infer a payment, exemption, refund or personal eligibility.
- Exit 2 covers invalid or unmatched queries, 4 blocked or rate limited
  requests, 5 network failures and 6 changed or future tables.

The [Council site](https://teachingcouncil.nz/en/privacy-policy) links its
privacy policy. No open licence or commercial reuse grant was identified for
the fee tables. Check permission before reuse. See [source notes](references/source-notes.md).
