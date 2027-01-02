---
name: oranga-tamariki-statistics
description: "Get official Oranga Tamariki totals for New Zealand: reports of concern about children, children in state care, entries to care, and care and youth justice family group conferences, by region, ethnic group and year. Use for how many children are in care or whether reports of concern are rising in a region. Group totals only. Not for individual children or cases, reporting a concern, child poverty or court data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data; the site sometimes blocks automated requests"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Oranga Tamariki — Ministry for Children"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.orangatamariki.govt.nz/about-us/information-releases/statistics-about-how-we-work-with-children/"
  thecolab.allowed_domains: "www.orangatamariki.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Oranga Tamariki statistics

Reads the "Key data tables" workbook Oranga Tamariki publishes, using `scripts/cli.py`.

If someone is worried about a child, give them this first: Oranga Tamariki **0508 326 459**, or **111** if the child is in danger.

```bash
python3 scripts/cli.py measures
python3 scripts/cli.py get in-care
python3 scripts/cli.py get reports-of-concern --region northland
python3 scripts/cli.py get in-care --by ethnicity
python3 scripts/cli.py get entries-to-care --by age --year 2024/25
python3 scripts/cli.py get baby-entries-to-care --by region --json
```

- `get MEASURE` shows the national total for every year. `--region` and `--ethnicity` narrow it.
- `--by region|ethnicity` splits the newest year, or the year given with `--year`. The two entries measures also have `--by age` and `--by pathway`.
- Every command takes `--json`.

## Rules for hidden figures

- `value: null` is never a zero. `status` says why: suppressed for privacy (`S`), an unexplained `-`, blank, or withheld because the source looks wrong.
- **Never work out a suppressed figure** from totals, other groups or other years, even if asked. Don't give a range or a guess.
- Never try to identify a child or family from these figures.

## Reading the answer

- All values are **counts**, not rates. A bigger region will usually have more.
- Say which count it is. `reports-of-concern` counts a child once for each report. `reports-of-concern-children` counts each child once in the year. The same applies to the other pairs.
- A report of concern is not a finding that a child was harmed.
- `in-care` is a count on 30 June and leaves out short-term warrants. The other measures cover the year to 30 June.
- Regions are Oranga Tamariki's own. Northland is `Te Tai Tokerau`. They changed after 2023, and youth justice uses different ones. Repeat any warning about this.
- Māori-Pacific children are a separate group from Māori and from Pacific.
- Repeat any `STALE` warning. On 22 December 2026 the newest figures were for the year to June 2025.

## Source and terms

Each run makes two requests: the statistics page, to find the current file, then the workbook. If the page is blocked, the last known file is used and a warning says so.
Licence: [CC BY 3.0 NZ](https://www.orangatamariki.govt.nz/about-this-site/copyright/), credit Oranga Tamariki. The site asks that its disclaimer and copyright notice go with anything you download or print.

`references/source-notes.md` covers the worksheets, source faults and error codes. Run `scripts/test_contract.py` for the offline checks and `scripts/smoke_test.py` for a live one.
