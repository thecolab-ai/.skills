---
name: nz-iponz-journal
description: "When the next IPONZ Journal is published, the publication and registration dates listed for a Journal issue number, the calendar for a year, and links to the last six general information PDFs. Covers New Zealand patent, trade mark and design Journal issues 1598 (August 2012) onward. Dates only: no search for individual trade marks, patents or designs advertised in it, no opposition deadlines worked out, and not the New Zealand Gazette or the Plant Variety Rights Journal."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Intellectual Property Office of New Zealand"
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
  thecolab.source_url: "https://www.iponz.govt.nz/about-iponz/the-journal/"
  thecolab.allowed_domains: "www.iponz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IPONZ Journal dates

Reads the calendar on IPONZ's [Journal page](https://www.iponz.govt.nz/about-iponz/the-journal/) live.
Run from the skill folder.

```sh
python3 scripts/cli.py next --json               # the next scheduled issue
python3 scripts/cli.py next --count 4
python3 scripts/cli.py issue 1770 --json         # one issue by number
python3 scripts/cli.py year 2027
python3 scripts/cli.py documents                 # recent general information PDFs
```

## Reading the answer

- `registration_date` is the date IPONZ lists beside the issue in its Registration column. Give it as
  listed. Do not work out opposition periods or other deadlines from it, and do not say that a
  particular mark, patent or design will be registered that day.
- `state` is judged by today's date in New Zealand (`meta.today_nz`):
  - `scheduled`: the listed date is still ahead. IPONZ calls these expected dates, so say "expected".
  - `published`: the date has gone by and the page links the issue's PDF.
  - `date passed`: the date has gone by but no PDF is linked. The page keeps only about six months of
    PDFs, so for old issues this is normal. For an issue due today or this week it may not be out yet.
- On the day an issue is due, `next` gives the one after it and a note names the issue due today. Pass on both.
- `registration_problem` explains a date that cannot be right. Issue 1683 is printed as 3 January 2019,
  before it was published. Quote `registration_text` and the problem, and do not correct it.
- `meta.cut_off_statement` is IPONZ's own sentence about the cut-off for a publication.
- The PDFs hold public notices, exhibitions, fees and closed days. Case advertisements have been
  online only since 10 December 2012 and are not covered here.
- If `meta.partial` is true, report what `meta.skipped` lists.

Exit codes: 2 bad request or an issue outside the calendar, 4 blocked, 5 IPONZ unreachable, 6 page changed
or the calendar has run out.

## Terms

Crown copyright. Free reproduction is allowed
[for personal or in-house use](https://www.iponz.govt.nz/about-iponz/copyright/) when accurate, current,
not misleading and acknowledged. See [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live question).
