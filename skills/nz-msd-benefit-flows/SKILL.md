---
name: nz-msd-benefit-flows
description: "Moves on and off New Zealand benefits: counts of main benefits granted and cancelled by MSD, and why benefits were cancelled (obtained work, transferred to another benefit, full-time study, left New Zealand, failed obligations, prison and more). By quarter for five years, by month for the past year, by benefit type, Work and Income region, gender, age or ethnicity. Use for 'how many people left the benefit for work' or 'how many Jobseeker grants last month'. Not how many people are on a benefit or sanctions (use msd-benefits-nz), not eligibility or one person's case."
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

# MSD benefit grants and cancellations

Moves on and off main benefits, from the Ministry of Social Development's
[quarterly Benefit Fact Sheets](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html)
and [Monthly Benefits Update](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/monthly-reporting/).

```bash
python3 skills/nz-msd-benefit-flows/scripts/cli.py monthly --json
python3 skills/nz-msd-benefit-flows/scripts/cli.py monthly --benefit "work ready" --trend --json
python3 skills/nz-msd-benefit-flows/scripts/cli.py quarterly --benefit "Sole Parent" --trend --json
python3 skills/nz-msd-benefit-flows/scripts/cli.py reasons --json
python3 skills/nz-msd-benefit-flows/scripts/cli.py reasons --reason "obtained work" --trend
python3 skills/nz-msd-benefit-flows/scripts/cli.py reasons --benefit Jobseeker --json
python3 skills/nz-msd-benefit-flows/scripts/cli.py regions --region Northland --quarter Jun-26
python3 skills/nz-msd-benefit-flows/scripts/cli.py people --by age --flow cancels --benefit Jobseeker
```

| Command | Gives | Periods |
|---|---|---|
| `monthly` | grants, cancellations and three broad reasons, all main benefits, Jobseeker (and its two parts) or Sole Parent | about 14 months |
| `quarterly` | grants and cancellations for each benefit | five years |
| `reasons` | ten cancellation reasons across all main benefits | five years |
| `reasons --benefit` | the same for one benefit, with MSD's percentage | newest quarter only |
| `regions` | grants and cancellations by Work and Income region, all main benefits | five years |
| `people` | by gender, age or ethnicity, with MSD's percentage | newest quarter only |

The newest period is given unless `--quarter`, `--month` or `--trend` is used. `--flow` picks grants or cancels.

## Reading the answer

- **These are events, not people.** One person can be granted and cancelled several times. Say "17,394
  cancellations because of work", not "17,394 people got jobs".
- "Obtained work" is the recorded reason. It does not say the job lasted or what kind it was.
- A move from one benefit to another counts as a cancellation and a grant. It is not leaving the benefit system.
- Do not take grants minus cancellations as the change in people on a benefit. For that, use `msd-benefits-nz`.
- Monthly and quarterly "Other" differ. The month has only three reasons. The quarter lists study, leaving
  New Zealand, prison, failed obligations and more.
- Region "Other" is national units, wherever the person lives. Kāpiti moved from Central to Wellington in the
  March 2024 quarter, and `meta.warnings` says when that matters.
- `null` with `..._withheld` means suppressed or unreadable, never zero. Working age is 18 to 64.

Local work cancellations by month, sanctions, and people on a benefit are in `msd-benefits-nz`. This skill does
not explain why numbers moved or say who qualifies.

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the
Ministry of Social Development and give the workbook link in `source_url`.

Tables, definitions and traps: `references/source-notes.md`. Code: `scripts/cli.py`, with
`scripts/msd_files.py` to find the workbook and `scripts/msd_workbook.py` to read it.
