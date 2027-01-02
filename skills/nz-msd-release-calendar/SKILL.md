---
name: nz-msd-release-calendar
description: "When New Zealand's Ministry of Social Development (MSD) will next publish its benefit numbers and housing register figures: the official release timetable for the Monthly Benefits Update, the Monthly Housing Update (Social Housing Register and emergency housing) and the quarterly Benefit Fact Sheets, plus which month or quarter is out now. Use for 'when do the December benefit numbers come out' or 'what does MSD publish in January'. Not the figures themselves (use msd-benefits-nz or public-housing-nz), not benefit payment dates, and not Stats NZ releases (use nz-stats-release-calendar)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-policy"
  thecolab.source_owner: "Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "12h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/index.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD release calendar

Publication dates for the Ministry of Social Development's benefit and housing statistics, read from the
"Release timetable" on each of its statistics pages.

| `--series` | Release | Covers |
|---|---|---|
| `benefits-monthly` | Monthly Benefits Update | People on a benefit, by month |
| `housing-monthly` | Monthly Housing Update | Social Housing Register and emergency housing, by month |
| `benefits-quarterly` | Benefit Fact Sheets | Detailed benefit tables, by quarter |

```bash
python3 skills/nz-msd-release-calendar/scripts/cli.py schedule --period "December 2026" --json
python3 skills/nz-msd-release-calendar/scripts/cli.py schedule --published-in 2027-01
python3 skills/nz-msd-release-calendar/scripts/cli.py schedule --series housing-monthly --json
python3 skills/nz-msd-release-calendar/scripts/cli.py latest --json
```

- `schedule`: listed releases. `--period` is what the figures are **for**. `--published-in` is when they
  **come out**. December figures come out in January, so choose the right one and state both dates.
- `latest`: what is out now and the next scheduled date for each series.

## Reading the answer

- MSD gives a date only. Do not state a time of day.
- Never work out a date beyond the table. `timetable_ends` gives the last period listed for each series:
  after that, say MSD has not published a date yet.
- MSD drops a release from the table once it is out. For an earlier period, see `latest`.
- In `latest`, `overdue_reporting_period` names a release whose date has passed but is not out. In `schedule`,
  `date_passed: true` with an older `out_now` means the release is late or the page has not been updated.
- `partial` means a page or row could not be read. `warnings` names it.
- `latest_data` is the date MSD last changed the page, not a release date.

For the figures use `msd-benefits-nz` or `public-housing-nz`.

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html) unless MSD says
otherwise. Credit the Ministry of Social Development.

Layout, traps and tests: `references/source-notes.md`. Code: `scripts/cli.py`.
