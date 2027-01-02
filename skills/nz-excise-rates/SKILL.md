---
name: nz-excise-rates
description: "New Zealand excise rates for alcohol and tobacco as Customs publishes them: excise duty on beer, wine, cider, RTDs and spirits by alcohol strength, the Pae Ora (Healthy Futures) alcohol levy, and duty on cigarettes, cigars, rolling and heated tobacco. Gives current, coming and past rates with units, start dates and GST status. Use for what the alcohol or tobacco tax rate is, was or will be. Does not calculate duty on a product and does not cover fuel excise, import duty, GST or duty-free limits."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/about-us/news/important-notices"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ excise rates for alcohol and tobacco

Customs publishes new rates in a notice: tobacco each January, alcohol and the alcohol levy
each July. This finds the newest notice, or a past one, and gives its table.

```bash
python3 skills/nz-excise-rates/scripts/cli.py alcohol
python3 skills/nz-excise-rates/scripts/cli.py alcohol-levy --json
python3 skills/nz-excise-rates/scripts/cli.py tobacco
python3 skills/nz-excise-rates/scripts/cli.py tobacco --year 2025
python3 skills/nz-excise-rates/scripts/cli.py alcohol --year 2023
```

`--year` is the year the new rates started, from 2020.

## Reading the answer

- Each line has one or two `rates`: the old and the new. Read `heading`, `starts` and `ends`
  before quoting. A notice can come out weeks before its rates start, and a note says so. Check
  the earlier column and its dates. A historical "Current" heading refers to the time of the notice.
- If `meta.partial` is true, check the notes. Do not quote an older table as current when the
  expected annual update is missing.
- `printed` is Customs' wording. `amount`, `money_unit` and `per` are its parts.
- Mind the unit. "Per litre of alcohol" is per litre of pure alcohol, "per litre of beverage"
  is per litre of the drink, and one table mixes both, and mixes cents and dollars.
- KTC means a kilogram of tobacco content.
- The 2026 levy notice prints "$2.6570 cents per litre". `money_unit` says it is unclear. Quote
  it as printed, say so, and point to the levy order in `meta.links`.
- GST is stated in the heading ("excl. GST"). A note says when the notice does not state it.
- The alcohol levy is charged as well as excise duty. They are two answers.
- Notices from 2020 to 2024 print no alcohol strengths beside the excise rates. Then
  `applies_to` is null. Do not fill it in from another year. `text_above` tells tables apart.
- Do not work out the duty on a bottle, a pack or an import. Give the rate and the unit. The
  legal order and the Working Tariff Document decide what applies.

Fuel excise is not covered. For when excise returns are due use `nz-excise-due-dates`. For import
duty use `customs-tariff-nz`.

See `references/source-notes.md` for how notices are found.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.
