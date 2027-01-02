---
name: nz-teachnz-awards
description: "Find New Zealand teaching scholarships, study awards, study support grants and sabbaticals from the Ministry of Education (TeachNZ), with how much they pay, how many places there are, when applications open and close, bonding and eligibility text. Use for becoming a teacher, career-changer or Kupe scholarships, and paid study leave for current teachers and principals. Not for university scholarships, student loans or allowances, teacher pay rates, or deciding who qualifies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education (Education Workforce)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://workforce.education.govt.nz/becoming-teacher-new-zealand/become-teacher-scholarships/teachnz-scholarships"
  thecolab.allowed_domains: "workforce.education.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TeachNZ scholarships, study awards and sabbaticals

Reads the Ministry of Education's [Education Workforce](https://workforce.education.govt.nz/) pages live. Run from the repository root.

```bash
python3 skills/nz-teachnz-awards/scripts/cli.py list --json
python3 skills/nz-teachnz-awards/scripts/cli.py rounds student-teachers --json
python3 skills/nz-teachnz-awards/scripts/cli.py show "Te Huarau" --json
```

- `list [--group GROUP]` - names and links from the three directories.
- `rounds GROUP` - each programme's published places, amounts, application dates and bonding. It reads one page per programme.
- `show NAME` - one programme with its eligibility and other text. A name, or part of one, that fits several programmes is an error that lists them. `meta.other_matches` names similar programmes for another group.

Groups are `student-teachers`, `teachers` and `principals`. Without `--json` the output is plain text.

## Reading the results

- `rounds` in a result is the page's key-facts table. `facts` holds the Ministry's own labels and wording. `applications_open` and `applications_close` are NZ calendar dates, and are null when the page does not give plain dates.
- **The award year is not the application year.** "Study Award 2027" took applications in 2026. Scholarship tables name no award year, so `award_year` is null.
- **Say what an allowance covers.** Some are per year and some are for the whole of the study. Quote the wording.
- FTTE means full-time teacher equivalent. "75 FTTE" is not 75 people.
- `application_notices` is how the page itself describes the round, including closed rounds. The tables show the latest round published, which can be over. Never present a closed round's dates as the next one.
- `amounts_as_published` holds every sentence with a dollar sign. Paid leave and "fees paid" have no dollar sign, so no amounts does not mean no funding.
- Give `page_last_updated` with the answer. Some pages are a year or more old. `latest_data` is the newest of them.
- Fulbright and BLAKE run their own applications, so their pages have notices and no table.
- `partial: true` means pages or directory entries in `skipped_items` could not be read. Name them.

The eligibility text is for the reader to apply. Do not decide whether someone qualifies.

## Errors

Exit 2 is an unknown group or name, 4 blocked or rate limited, 5 a network failure and 6 a changed page layout.

## Terms

[CC BY 3.0 NZ](https://workforce.education.govt.nz/copyright) unless a page says otherwise. Credit the Ministry of Education and link the page. See [source notes](references/source-notes.md).
