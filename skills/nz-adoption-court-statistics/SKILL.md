---
name: nz-adoption-court-statistics
description: "Look up how many adoption applications were filed and granted at each New Zealand court and nationally, each June year since 2016, from Ministry of Justice figures. Use for \"how many adoptions were there last year\", \"adoption applications at Wellington or Manukau court\", \"are adoptions falling\", \"how many applications were not granted\" or \"age and gender of adopted children\". Each application is one child. Not overseas (intercountry) adoptions, pet adoptions, foster or Oranga Tamariki care, how to adopt, individual cases or a court's success rate."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Justice, republished by Figure.NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/N6mKukKlOO83cR2o"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ adoption court statistics

Adoption applications filed and granted, by court and June year, from the Ministry of Justice's children adopted tables.
The numbers come from the copy of the Ministry's workbook that Figure.NZ publishes.

## Commands

```bash
python3 skills/nz-adoption-court-statistics/scripts/cli.py national
python3 skills/nz-adoption-court-statistics/scripts/cli.py court Wellington --json
python3 skills/nz-adoption-court-statistics/scripts/cli.py courts --year 2025 --json
python3 skills/nz-adoption-court-statistics/scripts/cli.py courts --area Waikato
python3 skills/nz-adoption-court-statistics/scripts/cli.py children --year 2024
```

| Command | Answers |
|---|---|
| `national` | filed, granted, not granted and decided each year |
| `court NAME` | filed and granted at one court each year |
| `courts` | every court and area total in one year (default latest) |
| `children` | gender and age group of children in granted applications |

`--year` takes a June year, 2016 on. Macrons are optional in names. An unknown court or year is an error that lists the
valid ones. All commands take `--json`. Each run makes two requests, 5 seconds apart, as the site asks.

## Answering

- **Never turn filed and granted into a success rate.** Granted counts use the year of the decision and the court that
  holds the case now. `not_granted` and `decided` are only published nationally.
- **Say the year ends 30 June.** 2025 means July 2024 to June 2025.
- One application is one child. The counts include children adopted by their own parents, for example after surrogacy.
- Overseas (intercountry) adoptions are not counted.
- 0 is a published zero. `null` means the source gave no figure: do not call it zero.
- Some closed courts are counted under the court that took over, so a missing court is not zero either.
- Court numbers are small. Do not use them to guess about a family or case.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on the table. Credit the Ministry of Justice and Figure.NZ
([terms](https://figure.nz/get-involved/our-terms)).

## Resources

- `scripts/cli.py`, `scripts/adoptions.py`, `scripts/xlsx.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: layout and checks
