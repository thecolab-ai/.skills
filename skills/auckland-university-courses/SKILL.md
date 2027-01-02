---
name: auckland-university-courses
description: "Check University of Auckland course points, level, published prerequisites and restrictions, campuses, terms and scheduled start dates by paper code and study year in New Zealand. Private study or research only. No class times, enrolment or seat availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "education"
  thecolab.source_owner: "University of Auckland"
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
  thecolab.source_url: "https://study.auckland.ac.nz/ords/r/uoa/catalogue/course"
  thecolab.allowed_domains: "study.auckland.ac.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Auckland course schedules

For private study or research, read one course in the
[University catalogue](https://study.auckland.ac.nz/ords/r/uoa/catalogue/).
Run from this skill directory.

```bash
python3 scripts/cli.py COMPSCI101 --year 2027
python3 scripts/cli.py "NURSING 105" --year 2027 --json
python3 scripts/cli.py BUSINFO700 --year 2027
```

Use a subject, course number including any suffix, and four-digit year.
Quote codes with spaces. Macrons, quote marks and dash separators are
accepted, so `MĀORI–130` queries `MAORI 130`. Separate a letter-prefixed number from its
subject with a space as in `"ACADINT A01"`. Explicit zero points are valid.
Omit spaces within the subject. Preserve the course
title, points, stage and each Scheduled row's term, campus and start date.
Calendar dates use Pacific/Auckland. Do not assume all courses in a term
start on the same day.

Report the outline version, publication date (`latest_data`), effective
term, source URL and UTC retrieval time. The Scheduled table can list
terms earlier than the outline version. No separate schedule update
date is supplied. Include returned versus total entries and all partial
warnings and skipped rows. An unlisted course or missing table does
not establish cancellation.

Keep the labelled conditions in `meta.requirements` together. They cover
the outline's prerequisites, corequisites and restrictions panel only.
A missing panel leaves requirements unknown. Do not decide eligibility.
The total counts schedule rows only. Skips can include an unreadable panel.

The public outline can change. Check the course link for delivery conditions.
The university directs enrolled students to Canvas for current information.
No individual class times, enrolment status, eligibility or available places.

## Reuse

The [course outline copyright notice](https://study.auckland.ac.nz/ords/r/uoa/catalogue/course?p0_catalogue_term=99&p0_catalogue_year=2027&p6_code=COMPSCI+101)
permits copying course content for private study or research. No third-party
uploads, further copying, sale, alteration, reproduction or redistribution
to others. Third-party material may be licensed separately. MIT covers the
code. See [source notes](references/source-notes.md).
