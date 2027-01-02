---
name: nz-bettr-online-gp-fees
description: "What a Bettr online doctor appointment costs in New Zealand by phone or video: prices for under 14s, teenagers and adults, enrolled or casual, with or without a Community Services Card, and overseas visitors, plus the night and public holiday surcharge and opening hours. Bettr is the 24/7 telehealth service of Tāmaki Health. No bookings, wait times, medical advice, or other GP or telehealth providers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Bettr Online Doctors (Tāmaki Health)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.bettr.co.nz/pricing/"
  thecolab.allowed_domains: "www.bettr.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bettr online doctor prices

Read what Bettr Online Doctors, the telehealth service of Tāmaki Health, publishes about its
[prices](https://www.bettr.co.nz/pricing/) and [opening hours](https://www.bettr.co.nz/online-doctors/opening-hours/).

```bash
python3 skills/nz-bettr-online-gp-fees/scripts/cli.py prices
python3 skills/nz-bettr-online-gp-fees/scripts/cli.py prices --patient casual --json
python3 skills/nz-bettr-online-gp-fees/scripts/cli.py hours
```

## Reporting

- Prices are New Zealand dollars for one phone or video appointment. Both cost the same.
- Give the patient type, age group and card with each price. CSC means Community Services Card.
- "Enrolled" means enrolled with a Tāmaki Health clinic (White Cross, Local Doctors and some partners). A person enrolled
  with any other GP is a casual patient here.
- Give the surcharge as its own line with the printed times and exclusions. It is not in the listed prices. Do not add it
  up for the user.
- **Read the notes for CONFLICT.** Bettr has a second page with other prices. When `other_page_price` is present, give both
  prices and tell the user to check the price when booking.
- `amount_nzd` is 0 only when the page prints "FREE".
- The hours are those of the service. They do not mean that an appointment is free now.
- Give the date in `latest_data`. It is the day the page was last changed.
- If `partial` is true, name what is in `skipped` or in the notes.

Terms: Bettr publishes no reuse licence and marks its pages "All rights reserved". Its
[terms page](https://www.bettr.co.nz/telehealth-consent-privacy-terms-conditions/) covers only consent and patient
privacy. Credit Bettr and link to its price page.

In an emergency call 111. Healthline is 0800 611 116. For clinics in person use `nz-healthpoint`.

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` fetches the pages and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs
offline with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live site. See
[source notes](references/source-notes.md).
