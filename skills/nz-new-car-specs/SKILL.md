---
name: nz-new-car-specs
description: "Look up NZ Autocar new car prices by make and variant in New Zealand. Returns RRP, advertised offers, WLTP fuel consumption or electricity use, EV range, CO₂ and powertrain specs. No dealer stock, drive-away quotes or running costs."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Autocar"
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
  thecolab.source_url: "https://nzautocar.co.nz/new-car-prices/?range=all"
  thecolab.allowed_domains: "nzautocar.co.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Autocar new car guide

Run under Python 3.10+ from the skill folder. This site refuses some cloud servers with HTTP 403. Run it from a home connection.

```bash
python3 scripts/cli.py Toyota --model "RAV4 GX"
python3 scripts/cli.py Dongfeng --model Box --json
python3 scripts/cli.py Mercedes-Benz --model "Vito Tourer" --json
```

The make must match the guide, ignoring case, accents and quote or dash variants. Omit `--model` for all its variants, or use part of a variant name. Model codes such as CX-5 also match CX5. Both filters run locally on the single [all-brands page](https://nzautocar.co.nz/new-car-prices/?range=all). No match is an input error.

- Report the variant, guide month in Pacific/Auckland, UTC retrieval time, source link and any missing fields. The publisher describes daily updates. Only the month appears in the guide title. Individual revisions are unknown.
- Show the NZD RRP including GST separately from the advertised offer. Keep the end label verbatim. Missing years and end dates are unknown. POA means price on application. No stock, validity, conditions, on-road costs or drive-away total confirmed.
- WLTP combined consumption uses kWh/100km for electric vehicles and L/100km for other classified vehicles, including plug-in hybrids. EV range is the claimed electric-only range in km. CO₂ is combined tailpipe g/km. A dash means unknown, even if another variant has a figure.
- JSON includes the guide's engine, transmission and drive codes, peak power in kW, torque in Nm, kerb weight in kg and claimed 0–100 km/h time in seconds. Specs use source strings including paired values. Null means unavailable. Preserve the publisher's codes and units.
- The guide's filters also supply `body_style`, `seats`, `braked_towing_kg` and `spare_tyre` as strings. A missing figure is unknown. A spare tyre value of `none` is an explicit listing.

`total` counts all matches and `guide_total` counts variants on the page. Report warnings about older editions or skipped variants. Future editions and inconsistent totals fail. See [source notes](references/source-notes.md).

© Autocar Limited. All rights reserved. The linked [terms](https://nzautocar.co.nz/contact-us/terms-and-conditions/) cover magazine subscriptions. No open licence or commercial reuse grant was found. Check permission before reusing data.

An intact guide explicitly showing zero models returns an empty list with prices unknown. A missed search with skipped variants exits 6.
