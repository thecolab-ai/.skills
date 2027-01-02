---
name: nz-electrical-training
description: "Find training providers listed by New Zealand’s Electrical Workers Registration Board by name, course or region, including electrical safety training, competency programmes, theory and practical assessments. No course dates, enrolment or site-specific availability."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Electrical Workers Registration Board"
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
  thecolab.source_url: "https://www.ewrb.govt.nz/courses-and-exams/find-a-training-provider/"
  thecolab.allowed_domains: "www.ewrb.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ electrical training providers

Use Python 3.10+ and internet access from this directory. The
[Board directory](https://www.ewrb.govt.nz/courses-and-exams/find-a-training-provider/)
refuses some cloud servers. A home connection may work but can also
receive an intermittent challenge. If blocked, stop and report unknown.

```bash
python3 scripts/cli.py --region Timaru --course Theory
python3 scripts/cli.py --provider "Otago Polytechnic" --json
python3 scripts/cli.py --note "Limited Certificate" --json
```

Omit filters for the full listing. Combine provider and course fragments
with an exact listed region. Case and macrons are ignored. The Board
lists “Competency programme” and “Competence programme for endorsed
classes” separately. Check the original labels.

Use `--note` for fragments of the four recognised excerpts about limited
certificates, on-demand, online or distance training. It searches only
`note_excerpts`. Use `note_details` to keep any explicit safety training
heading with its excerpt. A missing heading leaves the course unspecified.
All filters apply to the provider independently.

A provider matching both filters may teach the course elsewhere. Never
infer a particular course runs in a particular town. Keep qualifications
in names and quote any note excerpts as fragments. If `notes_present`
is true, refer to **Show details** on the linked directory for context
and restrictions. The CLI omits contact details and most free text.

Cite Electrical Workers Registration Board, © Crown copyright, URL, page
modification date, retrieval time in UTC, page count, total, matches,
skips and warnings. Provider approval dates, current approval, costs,
schedules and available places are unknown. A directory without provider records exits 6. No match in a populated directory exits 2, or 6 if
unreadable rows prevent verification.

The [copyright notice](https://www.ewrb.govt.nz/about-us/copyright/)
permits free reuse, copying and redistribution with acknowledgement of
source and copyright status. Third-party and linked materials have
separate terms. See [source notes](references/source-notes.md).
