---
name: melbourne-myki-fares
description: "Look up Melbourne myki Money two-hour and daily fares, caps and myki Pass rates by zone and fare class in Victoria, Australia. Includes the annual fare change notice. Excludes journey quotes, eligibility and regional fares."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
  thecolab.source_owner: "State of Victoria (Department of Transport and Planning)"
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
  thecolab.source_url: "https://transport.vic.gov.au/tickets-and-payments/fares/metropolitan-train-tram-and-bus-fares"
  thecolab.allowed_domains: "transport.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne myki fares

Use this folder to read the [metropolitan fare tables](https://transport.vic.gov.au/tickets-and-payments/fares/metropolitan-train-tram-and-bus-fares) alongside the [annual change and holiday notice](https://transport.vic.gov.au/news-and-resources/news/annual-fare-change).

```bash
python3 scripts/cli.py money --group full --json
python3 scripts/cli.py money --group concession
python3 scripts/cli.py pass --json
```

- Quote the displayed AUD amounts, fare labels, conditions and change notice together. Use local dates in Australia/Melbourne. The UTC timestamps show page updates and retrieval. The tables have no confirmed effective date. Never present these numbers as a confirmed charge or substitute future caps for zone rates.
- `meta.notice` includes the announcement, date, whether that date has arrived and whether the two Zone 1 + 2 daily prices and both pairs of weekend and public holiday caps match the announced amounts. This check says nothing about Zone 2 only, Pass or two-hour prices. Preserve the holiday periods as written. `notice.daily_caps` separates the announced weekday and weekend/public holiday amounts from the displayed table. A null comparison means a daily row was unreadable.
- `money` includes the Free Tram Zone, both paid zones, weekend and holiday caps, including the concession exception. N/A means inapplicable. `pass` separates weekly amounts from **daily** rates on longer passes. Keep the 325-day condition. Omit `--group` for both fare classes.
- Totals count all rows across these three tables before filtering. Report `meta.skipped` and `meta.warnings` for partial tables. A missing requested fare is unknown. Product names also accept the myki prefix and group names accept a fare suffix. Default fares, early bird rules, individual eligibility, ticket purchases and fare calculations are outside scope. If either page cannot be verified, no prices are returned.

© Copyright State of Victoria (Department of Transport and Planning). [Copyright terms](https://transport.vic.gov.au/website-terms/copyright) apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions including third-party content, images and branding. Text and tables extracted, reformatted and filtered. No endorsement implied.

See [source notes](references/source-notes.md), `scripts/provenance.py`, `scripts/test_contract.py` and `scripts/smoke_test.py`.

Transport Victoria’s robots.txt excludes API and journey planner paths. This lookup reads public web pages outside those paths.
