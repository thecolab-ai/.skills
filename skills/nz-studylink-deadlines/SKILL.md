---
name: nz-studylink-deadlines
description: "When to apply for StudyLink, and when StudyLink pays students around New Zealand public holidays. Answers whether 16 December is the last day to apply for a Student Loan or Student Allowance, when to declare income over Christmas, New Year, Waitangi, Easter, Anzac, King's Birthday, Matariki or Labour weekend, which pay days move, and when StudyLink offices and contact centres are closed. Also lists and reads StudyLink news notices. Not for payment amounts, the state of someone's application, university enrolment deadlines or Work and Income pay dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "StudyLink, Ministry of Social Development"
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
  thecolab.source_url: "https://www.studylink.govt.nz/about-studylink/news/index.html"
  thecolab.allowed_domains: "www.studylink.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# StudyLink deadlines and holiday pay dates

Reads StudyLink's public news notices and returns the dates in them with StudyLink's own wording. Times are New Zealand
time with the daylight saving offset included.

```bash
python3 skills/nz-studylink-deadlines/scripts/cli.py apply-date
python3 skills/nz-studylink-deadlines/scripts/cli.py holidays christmas --json
python3 skills/nz-studylink-deadlines/scripts/cli.py holidays
python3 skills/nz-studylink-deadlines/scripts/cli.py holidays easter --year 2025
python3 skills/nz-studylink-deadlines/scripts/cli.py usual
python3 skills/nz-studylink-deadlines/scripts/cli.py notices --year 2026
python3 skills/nz-studylink-deadlines/scripts/cli.py read 2026/summer-season-queries
```

- `apply-date` gives StudyLink's "apply by" date with what StudyLink says it means, and in `meta.when_to_apply` the
  standing rule for the Student Loan and the Student Allowance.
- `holidays` gives the moved pay days, the deadline for declaring income and the closures. Without a name it reads the
  holiday notices on the current news page. With `christmas`, `waitangi`, `easter`, `anzac`, `kings-birthday`,
  `matariki` or `labour` it finds the newest notice. A gap in the archive links stops the search before it can return
  an older year's notice. `--year` reads that year's archive by publication date.
- `usual` gives the ordinary weekly rule for declaring income, outside holidays.
- `notices` lists news items and `read` gives the full wording of one.

## Reading the answer

- `is_deadline: false` means StudyLink says the date is not a deadline. Call it a target. Always add the rule from
  `when_to_apply`: someone who applies after the course starts is paid only from the day they apply.
- Keep three dates apart: the normal pay day, the day it is paid instead, and `declare_before`, which is usually earlier
  than both. Two pay weeks can share one declaration deadline.
- `changed: false` with "No change" printed means the pay day stays as it is. `changed: null` means it could not be read.
- `closed` lists single closed days only. Opening days and spans of days are named in `not_read`. Quote them.
- `passed: true` means the deadline is already over. Say so.
- When `notes` says a notice does not say when to declare income, do not carry a deadline over from another holiday.
  `usual` gives the ordinary rule.
- If `notes` says every date has passed, the notice for the next holiday is not out yet. Do not reuse last year's dates.
- `printed` is StudyLink's text and `date` is the calendar date with the year worked out from the publication date and
  weekday. `date: null` means that they do not fit together. Quote the printed text.
- `partial: true` means something is missing. It is named in `not_read`, `meta.warnings` or `meta.unavailable`.
- An empty `holidays` answer means that StudyLink lists no such notice, not that nothing changes.
- `Request Rejected` from StudyLink's firewall is reported as blocked (exit 4). Try again later.

A bank can take longer to show a payment. For hardship payment rates use `nz-student-hardship-rates`, and for loan
limits use `nz-student-loan-limits`.

Page structure and parser limits are in [source notes](references/source-notes.md).

## Terms

Material is © Crown copyright, Ministry of Social Development, licensed
[CC BY 4.0 International](https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html).
Attribute the Ministry of Social Development. The licence excludes logos and images, which this skill does not return.
