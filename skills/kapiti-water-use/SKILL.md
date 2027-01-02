---
name: kapiti-water-use
description: "Read Kāpiti Coast, New Zealand daily water use in litres by supply area, river and bore percentages by supply group and Waikanae borefield last-use dates. No household usage, water restrictions or water quality advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "kapiti-coast"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Kāpiti Coast District Council"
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
  thecolab.source_url: "https://www.kapiticoast.govt.nz/services/waters/water-supply/water-use/"
  thecolab.allowed_domains: "www.kapiticoast.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kāpiti Coast daily water use

Read the [Kāpiti Coast District Council water report](https://www.kapiticoast.govt.nz/services/waters/water-supply/water-use/)
from the skill directory. One request returns both tables for all areas.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Quote daily consumption in litres for Waikanae, Paraparaumu/Raumati,
  Paekākāriki or Ōtaki. Paraparaumu and Raumati share a figure.
- The potable supply table groups Paraparaumu, Waikanae and Raumati
  together. Report river and bore percentages for the whole named group.
  The figures do not establish which water reached an individual tap.
- When published, `meta.waikanae_borefield_last_used` gives separate dates
  for `river_recharge` and `water_supply`. Keep them separate from daily
  readings. Missing dates are unknown. Report any `borefield_skipped`
  and `borefield_skipped_count` separately from skipped readings.
- Cite the council URL, report update (`latest_data`), separate page
  footer date (`footer_updated`), report age in New Zealand calendar
  days and UTC retrieval time. The two dates can differ. The exact
  consumption day is unknown. Avoid labelling it today's or yesterday's use.
- Give the number returned, total and any skipped readings. Missing
  readings are unknown. This daily report carries a warning after three days.
  Some cloud requests receive HTTP 403. Try a home connection if blocked.

## Reuse

© Kāpiti Coast District Council. The [copyright and conditions of use](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
limit use to what the Copyright Act 1994 permits. Substantial republication
requires prior written permission. Identify the council clearly in links,
avoid framing and respect third-party rights. No open licence is stated.
See [source notes](references/source-notes.md).
