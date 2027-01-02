---
name: au-pension-limits
description: "Look up Australian Age Pension asset limits for homeowners and non-homeowners or fortnightly income cut-off points for singles and couples, including transitional rates. Excludes taper calculations, income free areas, eligibility and payment estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.servicesaustralia.gov.au/assets-test-for-age-pension?context=22526"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Age Pension limits

Use Python 3.10+ and time zone data from this skill directory. Allow
at least 10 seconds between calls to Services Australia.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --test income
```

- The default `--test assets` reads the full pension limit and the part
  and transitional pension cut-offs. Keep homeowner and non-homeowner
  values separate. Quote only the rules
  in the returned notice, including any Rent Assistance qualification.
- [Income](https://www.servicesaustralia.gov.au/income-test-for-age-pension?context=22526)
  gives cut-offs in AUD per fortnight. Rent Assistance or Work Bonus may
  raise them. Living outside Australia may lower them. Excludes free areas,
  reduction rates and adjustments for individual circumstances.
- Couple amounts are combined. Quote the full situation including illness
  or one eligible partner, schedule, column, amount and applicable caveats.
  Do not calculate entitlements or assess eligibility.

Add `--json` to either query. Include URL, page revision (`latest_data`),
UTC retrieval time, expected and returned limits. Only the part and
transitional asset tables give separate effective dates. Report skipped
limits and schedules as unknown when `partial` is true.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
