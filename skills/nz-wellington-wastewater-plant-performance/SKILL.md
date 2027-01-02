---
name: nz-wellington-wastewater-plant-performance
description: "Read the operator's latest monthly report for the Moa Point, Porirua, Seaview or Western (Karori) wastewater treatment plant in Wellington: whether it was rated compliant or non-compliant with its consent, what unauthorised or partly treated discharges it reported, odour complaints and significant items. Lagged monthly statements for one published month, not live status. Does not cover sewer network overflows, water test results, plants outside metropolitan Wellington, or past months."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Tiaki Wai (formerly Wellington Water)"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.tiakiwai.co.nz/water-networks/topic/wastewater-2/wastewater-treatment-plants"
  thecolab.allowed_domains: "www.tiakiwai.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington wastewater treatment plant performance

The latest monthly statement on each [Tiaki Wai treatment plant page](https://www.tiakiwai.co.nz/water-networks/topic/wastewater-2/wastewater-treatment-plants).
The operator was formerly called Wellington Water. The four plants are Moa Point, Porirua, Seaview
(Hutt Valley) and Western (Karori).

## Commands

Run from this directory. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py report --plant "Moa Point"
python3 scripts/cli.py report --plant Porirua --json
python3 scripts/cli.py report --json
```

`report` reads one plant page, or all four one after another when `--plant` is left out.

## Answering

- Start with the month. Reports come out weeks or months late, so `reporting_month` is not today's state.
- Give `published_rating` and `discharges` together. In September 2026 Porirua was rated compliant and
  also reported an unauthorised discharge. Do not explain one away with the other.
- Quote the operator's words for discharges, odour complaints and items of significance. This is the
  operator's own rating, not a finding by the regional council.
- A field named in `not_stated` had no text on the page. That does not mean nothing happened.
- If `partial` is true, name the plants in `skipped` that could not be read.
- Older months are not on these pages. For sewer overflows use `nz-wellington-wastewater-overflows`,
  and for water tests near the outfalls use `nz-wellington-wastewater-monitoring`.

## Terms

© Tiaki Wai. The [terms](https://www.tiakiwai.co.nz/about-us/who-we-are/terms-and-conditions) allow
personal, informational or non-commercial use, reproduced accurately, with the source and
its copyright acknowledged. Commercial use needs the operator's permission.

See [source notes](references/source-notes.md) for how the pages are read.
