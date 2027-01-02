---
name: nz-abortion-services-statistics
description: "How many abortions were provided in New Zealand each year, from the Ministry of Health's abortion services annual reports: the national total, counts by district where the service was provided, counts by district where the person lived (early medical, surgical, later medical), and early medical abortions through national telehealth (DECIDE), regional telehealth or in person. Use for yearly abortion statistics, by district or by type. Totals only. Does not find a clinic or give medical, legal or safe-area information, and has no monthly figures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.health.govt.nz/publications/abortion-services-new-zealand-annual-report-2026"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ abortion services statistics

Reads the tables in the Word version of the Ministry of Health's
[abortion services annual report](https://www.health.govt.nz/publications/abortion-services-new-zealand-annual-report-2026).
The newest report is found through the site's sitemap.

```bash
python3 skills/nz-abortion-services-statistics/scripts/cli.py national --json
python3 skills/nz-abortion-services-statistics/scripts/cli.py service --json
python3 skills/nz-abortion-services-statistics/scripts/cli.py service --district "West Coast" --year 2020 --json
python3 skills/nz-abortion-services-statistics/scripts/cli.py home --district Waikato --json
python3 skills/nz-abortion-services-statistics/scripts/cli.py channels --json
```

| Command | Counts | Years |
|---|---|---|
| `national` | all procedures: surgical, medical, total | 2023 on |
| `service` | procedures by the district that provided them | 2020 on |
| `home` | procedures by the district the person lived in, by type | 2023 on |
| `channels` | early medical abortions by telehealth or in person | 2022 on |

- Years are calendar years of the data. The 2026 report covers 2025, so always give the data year.
- `service` leaves out the DECIDE national telehealth service. Give `national_telehealth_not_in_districts` with any
  answer about a district or all districts. For the national total use `national`, not a sum of districts.
- `service` and `home` are different measures. Say which one you are giving.
- `null` with `suppressed` means the report prints S: fewer than 10, hidden for privacy. It is not a zero. Do not work
  the hidden number out from totals.
- An empty `service` answer for a real district means the report does not list it. That is not a zero either.
- If `partial` is true, name what is in `skipped_records`. If `stale` or `edition_warning` is present, say so.

For clinics and how to get care, send people to [DECIDE](https://www.decide.org.nz/), not to these figures.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 report changed.

The report is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the Ministry of Health.
See [source notes](references/source-notes.md).
