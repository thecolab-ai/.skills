---
name: mana-travel-vaccine-prices
description: "Look up travel vaccination prices per dose and separate consultation charges at Mana Medical Centre in Paremata, New Zealand. Published prices only. No clinical advice, availability, course totals or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "porirua"
  thecolab.category: "health"
  thecolab.source_owner: "Mana Medical Centre Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.manamedical.co.nz/travel-vaccine-pricing/"
  thecolab.allowed_domains: "www.manamedical.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mana travel vaccine prices

Use for the published [travel price list](https://www.manamedical.co.nz/travel-vaccine-pricing/)
at Mana Medical Centre in Paremata. Run here with Python 3.10+.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --search Twinrix --json
python3 scripts/cli.py --search "Yellow Fever"
```

- Search either column by substring. The search also recognises Hep A/B
  (including combined products), both printed spellings of Japanese
  encephalitis and the abbreviated Dip, Tet row for diphtheria or tetanus.
  Other spelling variants may be missed. Preserve the printed labels.
- Keep the disease, product label, age qualifier, asterisk and NZD price
  **per dose** together. The clinic uses an asterisk for multiple doses.
  Keep both separate appointment ranges and conditions with any answer.
  Include any `meta.pricing_notes` on registration and changes of plan.
- Give the source, page modification and UTC retrieval times. Flag a page
  over a year old. The price effective date and current charges are unknown.
  Confirm with the clinic. No dosage guidance, selection, course totals,
  booking, eligibility or stock checks.
- Include returned and total row counts and name any skipped rows.
  The list has one page. All commands support `--json`. Exit 2 means
  invalid input or no match, 4 blocked, 5 network failure and 6
  unverifiable information.

© [Mana Medical Centre Ltd](https://www.manamedical.co.nz/). The site
claims copyright. No open licence or commercial reuse grant was found.
MIT covers the code. See [source notes](references/source-notes.md).
