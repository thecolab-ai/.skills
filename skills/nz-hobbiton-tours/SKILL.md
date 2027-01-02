---
name: nz-hobbiton-tours
description: "Check New Zealand Hobbiton Movie Set tour prices in NZD, child and family ticket rules, fare validity, duration and departure details at The Shire’s Rest or Matamata. Six shared tours only, no availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "matamata"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Hobbiton Movie Set Tours"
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
  thecolab.source_url: "https://www.hobbitontours.com/experiences/"
  thecolab.allowed_domains: "www.hobbitontours.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobbiton tickets and departure details

Read one of six shared tours from the [Hobbiton experiences directory](https://www.hobbitontours.com/experiences/)
with Python 3.10+ from the library root.

```bash
python3 skills/nz-hobbiton-tours/scripts/cli.py signature
python3 skills/nz-hobbiton-tours/scripts/cli.py evening --json
```

Choose `signature` for The Shire's Rest or `matamata` for the Information
Centre. Other panels are `lunch`, `evening` (banquet), `breakfast` (Second
Breakfast) and `behind` (Behind the Scenes). No special events, private
tours, alternate languages, live seats, booking calendar or payments.

Quote NZD prices with age bands, family composition, conditions, validity,
departure exceptions, both links and UTC retrieval time. The operator
lists local times (Pacific/Auckland). Free tickets still require allocation.
The page update date and validity of undated free offers are unknown.
Always include the warnings. At verification the visitor terms and tour
panels differed on age 14. Matamata duration varied between pages and
the banquet closure notice had a weekday/date conflict. Avoid resolving
these into eligibility or availability claims.

[Operator terms](https://www.hobbitontours.com/terms-and-conditions/)
cover entry, bookings and cancellations. On-site photos and recordings are
personal use only, with commercial use and distribution prohibited.
Hobbiton Movie Set Tours reserves all rights. No open licence or commercial
reuse grant for the website was identified. See [source notes](references/source-notes.md).
