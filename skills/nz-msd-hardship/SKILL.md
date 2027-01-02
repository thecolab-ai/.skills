---
name: nz-msd-hardship
description: "Work and Income (MSD) hardship assistance in New Zealand: how many hardship grants were made in a quarter and how many dollars were granted, nationally or by Work and Income region, for food, electricity and gas, medical costs, accommodation, school costs, driver licences and more, or by payment type (Special Needs Grant, benefit advance, Recoverable Assistance Payment). Five years of quarters. Also Civil Defence payments and people getting Temporary Additional Support, Disability Allowance or Accommodation Supplement. Not eligibility, how to apply or how much one person can get, not numbers on a benefit (use msd-benefits-nz) or the housing register."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD hardship assistance

Quarterly counts and dollars of hardship assistance granted by Work and Income, from the Ministry of
Social Development's [Benefit Fact Sheets](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html).
Five years of quarters, for New Zealand and each Work and Income region.

```bash
python3 skills/nz-msd-hardship/scripts/cli.py grants --json
python3 skills/nz-msd-hardship/scripts/cli.py grants --region Auckland --item food --json
python3 skills/nz-msd-hardship/scripts/cli.py grants --item electricity --trend --json
python3 skills/nz-msd-hardship/scripts/cli.py grants --region Northland --by type --quarter Jun-26
python3 skills/nz-msd-hardship/scripts/cli.py regions --item medical --json
python3 skills/nz-msd-hardship/scripts/cli.py supplementary --region "Bay of Plenty"
python3 skills/nz-msd-hardship/scripts/cli.py civil-defence --region "East Coast" --trend
python3 skills/nz-msd-hardship/scripts/cli.py options
```

- `grants`: number of grants and NZD, by `--by reason` (default) or `--by type`. Not both at once: MSD
  publishes no table of reason by type.
- `regions`: one reason or type for every region. Without `--item` it gives the total.
- `supplementary`: people getting Temporary Additional Support, Disability Allowance, Accommodation
  Supplement or Unsupported Child's / Orphan's Benefit at the end of the quarter.
- `civil-defence`: Civil Defence payments made.
- `options`: names to use. Without `--quarter` or `--trend`, the newest quarter is given.

## Reading the answer

- **Regional figures miss grants and Civil Defence payments made by national units** such as contact and processing centres. Those are
  counted under "Other regions": 278,601 of 329,286 food grants in the September 2026 quarter, and 122,013
  Civil Defence payments in the March 2023 quarter. Always pass on that warning. For food grants by where people live, use `msd-benefits-nz monthly --area`.
- Grants are not people. One person can have several. Never call the count "people helped".
- State the quarter. Do not add quarters to make people, or subtract to work out a hidden figure.
- `null` with `..._withheld` is suppressed for privacy, not published or unreadable. `0` is a real zero.
- Regional "Other" includes emergency housing grants. The national table lists them separately.
- Kāpiti moved from the Central to the Wellington region in March 2024. `meta.warnings` says when that matters.
- These are Work and Income regions, not council areas. "Taranaki" includes Whanganui and King Country,
  and "Nelson" includes Marlborough and the West Coast.

This does not say who qualifies or how much a person can get. For that, link to Work and Income.

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the
Ministry of Social Development and give the workbook link in `source_url`.

Layout, traps and tests: `references/source-notes.md`. Code: `scripts/cli.py`, with
`scripts/msd_files.py` to find the workbook and `scripts/msd_workbook.py` to read it.
