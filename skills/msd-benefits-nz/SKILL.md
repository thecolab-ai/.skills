---
name: msd-benefits-nz
description: "Current New Zealand benefit numbers from the Ministry of Social Development (MSD): how many people are on Jobseeker Support (the dole), Work Ready, Sole Parent Support, Supported Living Payment, Youth Payment, NZ Super or Veteran's Pension. Latest quarter and latest month, by district, regional council, Auckland local board, Work and Income region or service centre, and by gender, ethnicity, age and time on benefit. Also benefit sanctions and the traffic light system, and a quarterly series back to December 2014. Not for benefit rates, eligibility, payment dates, individual cases or the housing register (use public-housing-nz for that). No API key."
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
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD Benefits NZ

Official MSD benefit statistics as aggregate counts. Without a `--quarter`, every
command answers from the newest release MSD links on its statistics page.

| Period | Source |
|---|---|
| Newest month (about 14 months in the file) | Monthly benefits update workbook |
| Mar_20 to the newest quarter | The quarterly fact sheet workbook published for that quarter |
| Dec_14 to Dec_19 | December 2019 CSV release |

**Always say which period a figure is for.** Every answer carries it: `quarter` or
`month`, plus a readable `period`.

## Do not use this for

- Benefit rates, eligibility, payment dates or advice on a person's entitlement
- Individual cases (the source is aggregated and confidentialised)
- The public housing register or emergency housing: use `public-housing-nz`

## Commands

```bash
python3 skills/msd-benefits-nz/scripts/cli.py <command> [flags]
```

- `main-benefits [--quarter Sep_26] [--group NAME] [--gender | --ethnicity | --age | --duration | --subgroup] [--json]` - national counts. `--subgroup` splits Jobseeker Support into Work Ready and Health Condition or Disability
- `area NAME [--type ta|regional-council|auckland-board|service-centre|wi-region] [--quarter] [--group] [--gender | --ethnicity | --age | --duration] [--json]` - one area, Mar_20 onwards; default type is a district or city council area
- `region --region NAME [same flags] [--json]` - Work and Income region, Dec_14 onwards
- `monthly [--month Nov_26] [--area NAME --type ta|regional-council|wi-region] [--trend] [--json]` - month-end figures with the previous month and the same month last year
- `sanctions [--by benefit|region|children|reason|type|obligation-failures|warrant|traffic-light] [--quarter] [--trend] [--json]`
- `nz-super [--quarter] [--group NAME] [--age-group | --ethnicity] [--json]` - NZ Super and Veteran's Pension
- `trend --group NAME [--gender F|M] [--json]` - every quarter from Dec_14 to now
- `list-quarters [--csv national|nzs|region] [--json]`

Quarters are written `Sep_26` (`Sep-26` and `2026-09` also work).

## Examples

```bash
python3 skills/msd-benefits-nz/scripts/cli.py main-benefits --json
python3 skills/msd-benefits-nz/scripts/cli.py main-benefits --group "Jobseeker Support" --subgroup --json
python3 skills/msd-benefits-nz/scripts/cli.py main-benefits --quarter Sep_19 --group "Jobseeker Support" --ethnicity --json
python3 skills/msd-benefits-nz/scripts/cli.py area "Far North District" --group "Jobseeker Support" --json
python3 skills/msd-benefits-nz/scripts/cli.py area "Papakura" --type auckland-board --age --json
python3 skills/msd-benefits-nz/scripts/cli.py region --region "Auckland Metro" --group "Sole Parent Support" --json
python3 skills/msd-benefits-nz/scripts/cli.py monthly --json
python3 skills/msd-benefits-nz/scripts/cli.py monthly --area "Northland" --type regional-council --json
python3 skills/msd-benefits-nz/scripts/cli.py sanctions --by reason --json
python3 skills/msd-benefits-nz/scripts/cli.py nz-super --age-group --json
python3 skills/msd-benefits-nz/scripts/cli.py trend --group "Sole Parent Support" --gender F --json
python3 skills/msd-benefits-nz/scripts/cli.py list-quarters --json
```

## Reading the figures

- MSD randomly rounds counts to protect privacy, so parts may not add up to the published total. Totals after Dec_19 are MSD's own, never sums made here.
- `"count": null` comes with `status`: `suppressed` (hidden by MSD) or `not_published`. Never work a hidden value out from the totals.
- From December 2021 ethnicity is total response: one person can be in several groups, so do not add groups.
- From 2020 MSD does not publish cross-tabulations. Ask for one breakdown at a time; two exit `7`.
- "Other Main Benefits" includes Youth Payment in area figures, and in `trend` from Mar_20 only. The output says so.
- Sanctions are counted during a quarter. Traffic light colours are counted at its end.
- Area names must match, with or without "District", "City", "Council" or "Region". Anything else exits `2` with similar names or the options. "Auckland" differs by area type, so check the `area` in the answer.
- `warnings` says when the newest release looks too old. A changed layout exits `6`.

## Terms

Crown copyright, [CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the Ministry of Social Development and give the release link from `url`.

## Resources

- `scripts/cli.py` - commands; `scripts/msd_workbook.py` - reads MSD's workbook layout
- `references/api-notes.md` - files, layouts and traps
