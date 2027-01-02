---
name: northland-waitangi
description: "Read New Zealand Waitangi Treaty Grounds admission prices for NZ residents and international visitors, seasonal opening hours, tours, cultural performances and holiday exceptions. No booking, availability or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Waitangi Treaty Grounds"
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
  thecolab.source_url: "https://www.waitangi.org.nz/book/waitangi-admissions"
  thecolab.allowed_domains: "www.waitangi.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waitangi Treaty Grounds

Run from the skill folder for the full [admission table](https://www.waitangi.org.nz/book/waitangi-admissions) or [seasonal schedules](https://www.waitangi.org.nz/visit/opening-hours) in the Bay of Islands.

```bash
python3 scripts/cli.py prices --json
python3 scripts/cli.py hours
```

- Report prices in NZD with both dates, ticket conditions, validity and the resident ID requirement. The price table says ages 0–12 inclusive while the inclusions list says under 12. Quote the discrepancy when relevant. Do not decide eligibility.
- Give the period with each set of times. Include Christmas and Waitangi Day exceptions and the Waitangi Week note when applicable. The seasonal schedules have no year or update date. They cannot confirm that an activity will run on a particular date. No café hours, reservations or live vacancies.
- Both commands accept `--json`. Keep `meta` with `results`. Dates and times are Pacific/Auckland, retrieval is UTC. `latest_data` is the price schedule start or null for hours. Both pages are unpaged. Errors include invalid input (2), access refusal (4), network failure (5) and expired or incomplete data (6).

© Waitangi Treaty Grounds. [General terms and conditions](https://www.waitangi.org.nz/terms-and-conditions) state that general prices are in NZD including 15% GST and may change without notice. No open licence found. Check permission for reuse. See [source notes](references/source-notes.md).
