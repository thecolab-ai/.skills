---
name: northland-ferries
description: "Look up Northland Ferries passenger and vehicle timetables and public fares in New Zealand for Paihia to Russell, Opua to Okiato and Rawene to the Narrows. Includes published seasonal dates and weekday or holiday tables. No live sailings, fare totals or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "transport"
  thecolab.source_owner: "Northland Ferries"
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
  thecolab.source_url: "https://northlandferries.co.nz/"
  thecolab.allowed_domains: "northlandferries.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Ferries

Run one lookup from the skill folder. Each route returns both directions
and that crossing's published fare groups. All commands accept `--json`.

```bash
python3 scripts/cli.py paihia-russell --json
python3 scripts/cli.py opua-okiato
python3 scripts/cli.py rawene-narrows --json
```

- [Paihia–Russell passenger ferry](https://northlandferries.co.nz/bay-of-islands-ferry/)
  provides the displayed season only. Keep dates, asterisks and Waitangi
  drop-off conditions together. No year is inferred. Check each fare's
  return or one-way label.
- [Opua–Okiato vehicle ferry](https://northlandferries.co.nz/bay-of-islands-ferry/)
  is a shuttle. Quote both the approximate frequency in the timetable and
  the early and late intervals in `service`. Preserve the passenger policy,
  length bands and estimated prices.
- [Hokianga vehicle ferry](https://northlandferries.co.nz/hokianga-ferry/)
  connects Rawene and the Narrows near Kohukohu. Keep weekday and
  weekend/public holiday tables separate. At peak times the timetable
  can be suspended for shuttle service. The page has printed **12:00am**
  among daytime sailings from the Narrows. Flag the ambiguity if present.
  Do not assume either noon or a midnight service. Keep the per-axle
  and passenger conditions with the prices.

Report `meta.warnings` and the page date. `latest_data` is the operator's
page modification timestamp, which can be years old. It gives no effective
date. Retrieval is UTC, sailing times are local Pacific/Auckland (NZST or
NZDT) and prices are NZD. Preserve printed times and units. Do not infer
live operation, delays, availability, fare totals or eligibility. Excludes
resident cards, bookings and travel or loading advice.

© Northland Ferries. Its [terms and conditions](https://northlandferries.co.nz/terms-and-conditions/)
cover transport services and allow operational changes. No general reuse
licence was identified. The MIT licence covers the skill code.
See [source notes](references/source-notes.md) for parsing and error handling.
