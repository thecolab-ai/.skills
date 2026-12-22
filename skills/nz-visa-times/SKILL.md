---
name: nz-visa-times
description: "Look up how long Immigration New Zealand is taking to decide visa applications: visitor, partner, student, work (AEWV, working holiday, post-study), skilled migrant, parent and other resident visas, plus NZeTA, job check and employer accreditation wait times. Use for visa processing time, visa wait time, or whether visa times are getting longer or shorter. Returns published 50%, 80% and 90% points in working days for the last 4 weeks and 6 months, with the period and what each figure means. Does not cover visa fees, eligibility, advice, or the status of one person's application."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Immigration New Zealand"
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
  thecolab.source_url: "https://www.immigration.govt.nz/about-us/research-and-statistics/visa-processing-times-by-month/"
  thecolab.allowed_domains: "www.immigration.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# NZ Visa Times

Immigration New Zealand's published processing times, by visa type.

## Commands

```bash
python3 skills/nz-visa-times/scripts/cli.py list --json
python3 skills/nz-visa-times/scripts/cli.py times "partner visitor" --json
python3 skills/nz-visa-times/scripts/cli.py trend "skilled migrant" --json
python3 skills/nz-visa-times/scripts/cli.py waits visitor --match nzeta --json
```

- `times` gives the last 4 weeks and the newest full month. `trend` gives the 6 months on the page.
- `waits` reads the shorter weekly pages: `visitor`, `work`, `employer`, `student` or `resident`. Use it for NZeTA, job checks and employer accreditation.
- Part of a name returns every visa that matches. For example, "partner" returns the visitor, work and resident visas. Ask the user which one they mean. An unknown name is an error that lists the published types.

## What the figures mean

| Field | Meaning |
|---|---|
| `p50` | Half of the applications decided in the period took this many working days or fewer (the median). |
| `p80` | 80% took this many working days or fewer. |
| `p90` | 90% took this many working days or fewer. |

- They describe applications already decided. They are not a promise, and they leave out applications still waiting.
- Working days exclude Saturdays, Sundays and public holidays. A figure that spans Christmas covers more calendar time.
- `waits` figures are rounded by the source. "Average wait time" is the 50% point and "most completed within" is the 80% point. The page does not define its NZeTA figures.

## Dates

The pages do not state the day they were published, so `date_published` is null. Say so, and give the period instead: "the last 4 weeks, read on 22 December 2026" or the named month. `meta.latest_data` is the newest month on the page. A warning appears if that month is 3 or more months old.

## Limits

- The site sometimes refuses automated requests. The skill then returns a `blocked` error. Do not retry repeatedly or quote remembered figures. Give the user the `source_url` instead.
- The page keeps 6 months only. Older figures are not available here.
- Fees, eligibility and the status of a person's application are not covered. Do not turn these figures into advice about when to apply.

Terms and parser notes: `references/source-notes.md`. Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
