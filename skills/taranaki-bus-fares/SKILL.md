---
name: taranaki-bus-fares
description: "Look up New Zealand Te Pahi bus fares in Taranaki by zone count or published example journey. Includes youth, adult and Community Connect prices, cash-only route 103 and concession notes. No custom trip pricing or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.category: "transport"
  thecolab.source_owner: "Taranaki Regional Council"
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
  thecolab.source_url: "https://www.tepahi.govt.nz/bus-fares-and-bee-card/bus-fares-and-concessions/"
  thecolab.allowed_domains: "www.tepahi.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Taranaki bus fares

Look up [Te Pahi’s fare tables](https://www.tepahi.govt.nz/bus-fares-and-bee-card/bus-fares-and-concessions/).
Run in this directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --zones 2 --json
python3 scripts/cli.py --example Patea
```

All amounts are NZD. Times are local to Taranaki (Pacific/Auckland).
Report the displayed prices as undated. The effective date and current validity are unknown.

- Without filters, return the four standard rows and nine published one-way examples. A null example identifies a standard row. Zone counts 1–4 select both kinds. Example text selects only listed journeys by substring, ignoring case and macrons. Filters combine.
- Keep the payment method and age band (youth 5–18, adult 19+) with each fare. Route 103 Pātea–Hāwera has its own cash-only table and Community Services Card exception. Never use general zone fares for that example.
- Include applicable conditions in `meta.concessions`, particularly registration, timing and booking conditions. These are selected source notes. Do not infer eligibility, unlisted Sunday rules, reverse trips, transfers or a custom journey fare.
- JSON contains `meta` and `results`. Total counts both tables and examples before filtering. The page has no pagination. No match or invalid input exits 2, blocked or rate limited 4, unavailable 5 and changed or inconsistent data 6.

[Website terms](https://www.tepahi.govt.nz/help-and-contact/legal/website-terms-of-use/) apply. Taranaki Regional Council and its licensors retain intellectual property rights. No open licence is stated. The council warns that information may have been superseded. See [source notes](references/source-notes.md).
