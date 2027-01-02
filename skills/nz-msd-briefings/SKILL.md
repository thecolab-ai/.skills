---
name: nz-msd-briefings
description: "Which reports and aide-memoires New Zealand's Ministry of Social Development (MSD) gave its ministers: title, date provided and report number (REP/26/10/764), by month and portfolio (Social Development and Employment, its Associate Minister, Disability Issues, Youth, Associate Housing, Child Poverty Reduction). Use to find a ministerial briefing by topic, or its reference number for an OIA request. Titles only: the reports themselves are mostly not published, and some titles are withheld. Not Cabinet papers, OIA responses, ministers' diaries or other ministries' briefings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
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
  thecolab.source_url: "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/information-releases/index.html"
  thecolab.allowed_domains: "www.msd.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Reports MSD gave its ministers

Titles, dates and report numbers of the reports and aide-memoires the Ministry of Social Development gave
its ministers, from [MSD's published lists](https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/information-releases/index.html).
Social Development goes back to September 2018. The other portfolios start between 2022 and 2024.

```bash
python3 skills/nz-msd-briefings/scripts/cli.py reports --month 2026-10 --query jobseeker --json
python3 skills/nz-msd-briefings/scripts/cli.py reports --portfolio "child poverty" --json
python3 skills/nz-msd-briefings/scripts/cli.py reports --portfolio youth --since 2026-06
python3 skills/nz-msd-briefings/scripts/cli.py reports --portfolio "social development" --month 2023-03 --query housing --json
python3 skills/nz-msd-briefings/scripts/cli.py lists
python3 skills/nz-msd-briefings/scripts/cli.py lists --portfolio housing --json
```

- `reports`: without `--month` or `--since`, the newest list of each portfolio. These can be different months.
  `--query` needs every word to be in the title or report number, and also finds parts of words. There is no
  search of the reports' contents.
- `lists`: the portfolios, or every list published for one.
- One month across all portfolios takes about 20 seconds. Add `--portfolio` when it is known. A command reads
  at most 18 lists, so give `--portfolio` with a long `--since`.

## Reading the answer

- **These are titles, not the reports.** A report on the list has not necessarily been released. To ask for one,
  quote its `report_number` and `provided` date in an OIA request to MSD.
- `title_withheld: true` means MSD printed only the Official Information Act provision, such as `S9(2)(f)(iv)`.
  Do not guess the subject. When `--query` finds nothing, pass on the warning about withheld titles.
- `provided` is the date MSD lists. MSD's own typing errors are kept and named in `meta.warnings`.
- `portfolios` has more than one name when the same report is on several lists.
- `no_reports` lists months or weeks for which MSD says it gave that minister no reports.
- `lists_read` shows which months were read. Lists come out weeks after the month ends, so a missing month
  may just not be published yet.
- Reports to the Minister for Seniors are on the Office for Seniors site and are not read. The link is given.
- Before mid-2022 the Social Development lists also hold Disability Issues reports.

Not covered: Cabinet papers, OIA responses, reports from other ministries, ministers' diaries.

## Terms

[CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html). Credit the
Ministry of Social Development and link the list in `url`.

Page layouts and odd records: `references/source-notes.md`. Code: `scripts/cli.py`.
