---
name: au-fuel-tax-credits
description: "Australian business fuel tax credit rates by fuel acquisition date for 2025-26 and 2026-27. Read ATO cents per litre or kilogram for heavy vehicle travel on public roads and other business uses, including diesel, petrol, blends and duty-paid gas. No eligibility or BAS calculation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://www.ato.gov.au/businesses-and-organisations/income-deductions-and-concessions/incentives-and-concessions/fuel-schemes/fuel-tax-credits-business/rates-business/"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian business fuel tax credit rates

Use the Australian date the fuel was acquired. Run from the library root with
Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 skills/au-fuel-tax-credits/scripts/cli.py 2026-08-03 --fuel liquid
python3 skills/au-fuel-tax-credits/scripts/cli.py 2026-08-02 --fuel gas --json
python3 skills/au-fuel-tax-credits/scripts/cli.py 2026-04-01 --fuel e85
```

- Covers the ATO business schedules for [2025–26](https://www.ato.gov.au/businesses-and-organisations/income-deductions-and-concessions/incentives-and-concessions/fuel-schemes/fuel-tax-credits-business/rates-business/from-1-july-2025-to-30-june-2026)
  and [2026–27](https://www.ato.gov.au/businesses-and-organisations/income-deductions-and-concessions/incentives-and-concessions/fuel-schemes/fuel-tax-credits-business/rates-business/from-1-july-2026-to-30-june-2027)
  through today in Sydney. Each lookup reads one page. Report its update
  date (`latest_data`), table caption, acquisition date, URL and UTC
  retrieval time. If `effective_to` is null, include the warning about
  the missing end date. No projections.
- Omit `--fuel` for all six groups or use `liquid` (e.g. diesel or petrol),
  `blend` (B5, B20, E10), `e85`, `lpg` (duty paid), `gas` (duty-paid
  LNG or CNG) or `b100`. Report the number returned and total.
- Keep the two columns separate. `heavy_public_roads` covers heavy vehicles
  travelling on public roads. `other_business` includes auxiliary equipment.
  Report both rates with the exact unit (Australian cents per litre or
  kilogram) and corresponding notes. Preserve zero and decimal precision.
  The road user charge in the notes is separate from the published credit.
  No eligibility decision, tax advice or claim calculation.
  See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by date and fuel
and normalise whitespace.
