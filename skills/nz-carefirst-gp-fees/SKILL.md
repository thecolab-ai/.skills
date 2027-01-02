---
name: nz-carefirst-gp-fees
description: "Carefirst doctors in New Plymouth, Taranaki: what a GP visit, casual walk-in urgent care visit, ACC visit or prescription costs by age and Community Services Card, which clinics say they welcome new patients, clinic addresses and opening hours, and where to go after hours. Covers Merrilands, Bell Block, Moturoa, Westown and Carefirst Urgent Care only. No bookings, wait times, medical advice or other practices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Carefirst (New Plymouth)"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://carefirst.co.nz/fees/"
  thecolab.allowed_domains: "carefirst.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Carefirst GP fees and clinics

Read what Carefirst publishes about its New Plymouth clinics: [fees](https://carefirst.co.nz/fees/),
[enrolment](https://carefirst.co.nz/enrolments/), opening hours and
[after-hours care](https://carefirst.co.nz/after-hours-gp-care/).

```bash
python3 skills/nz-carefirst-gp-fees/scripts/cli.py fees
python3 skills/nz-carefirst-gp-fees/scripts/cli.py fees --table casual --json
python3 skills/nz-carefirst-gp-fees/scripts/cli.py fees --table "enrolled GP"
python3 skills/nz-carefirst-gp-fees/scripts/cli.py clinics
python3 skills/nz-carefirst-gp-fees/scripts/cli.py clinics --clinic Moturoa --json
python3 skills/nz-carefirst-gp-fees/scripts/cli.py after-hours
```

## Reporting

- Fees are in New Zealand dollars. Always say which table a fee comes from: enrolled GP, enrolled urgent care or casual
  urgent care. They differ a lot.
- Give the age group and the column, such as "CSC holders" (Community Services Card) or "ACC consult" (injuries).
- `amount_nzd` is 0 for "Free" and null for "N/A" or other wording. Use `printed` then.
- "table note" rows hold prescription, nurse and other charges, and say that long visits can cost more.
- Do not add fees together or work out what someone will pay.
- `new_patients` is "welcome", "not stated" or "read enrolment_statement". "Not stated" means unknown, not closed. Tell
  the person to phone the clinic.
- The urgent care clinic also sees people who are not enrolled.
- Read out `remarks`. They name days for which the clinic page gives no hours. Do not guess those hours.
- Give the date in `latest_data` or `page_changed`. Clinics may not update a page at once.
- If `partial` is true, name what is in `skipped`.

Carefirst publishes no website terms or reuse licence. Credit it and link to its [fee page](https://carefirst.co.nz/fees/).

In an emergency call 111. Healthline is 0800 611 116. For other practices use `nz-healthpoint`.

Exit codes: 2 bad input or unknown table or clinic, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` fetches the records and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs
offline with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live site. See
[source notes](references/source-notes.md).
