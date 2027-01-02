---
name: nz-defence-intakes
description: "Look up New Zealand Defence Force Army, Navy and Air Force recruitment intakes, listed roles, application months, selection and training dates. Excludes eligibility, live vacancies and individual applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "New Zealand Defence Force"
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
  thecolab.source_url: "https://www.defencecareers.mil.nz/army/careers/upcoming-intakes"
  thecolab.allowed_domains: "www.defencecareers.mil.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Defence Force recruitment intakes

From this directory, choose one service. Each command reads one public
schedule without signing in. Use the role filter for a case-insensitive
title fragment. “And” also matches “&”. It returns matching courses with
all their listed roles. Check the actual title, as “medic” also matches
“Medical Officer”.

```bash
python3 scripts/cli.py army --json
python3 scripts/cli.py navy --role chef
python3 scripts/cli.py air-force --json
```

- **Active Intakes means applications have closed.** For these courses
  report the selection confirmation month. For Currently Recruiting,
  quote the application months and any Closing Soon label. NZDF gives
  no exact deadline and says late applications may be considered.
- Include the course start and end dates (Pacific/Auckland), section,
  course and role notes, source URL and UTC retrieval time. The schedule
  update date is unknown. Dates and roles can change. A listed role
  does not establish a vacancy or availability for an individual.
- A null role list means roles are unknown. NZDF says some roles are
  unlisted. A search miss applies only to the roles shown. Include
  `courses_without_listed_roles` when explaining a filtered result. Report
  `returned` versus `total` courses and disclose `partial` and every
  skipped course or role. No paging.

Credit New Zealand Defence Force, Defence Careers. See the [privacy
policy](https://www.defencecareers.mil.nz/privacy-policy). No specific
reuse licence was identified on these pages. Preserve links and check
permission before redistribution. For ClaudeBot and Meta AI agents,
robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).
