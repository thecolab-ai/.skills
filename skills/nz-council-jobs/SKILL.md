---
name: nz-council-jobs
description: "Search New Zealand local government jobs advertised on Taituarā LGJobs by title, job type and listed council or location. Returns vacancy links and closing dates. Only covers the board, with no applications or confirmation that a role is still open."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Taituarā – Local Government Professionals Aotearoa"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://lgjobs.careercentre.net.nz/Job/Rss"
  thecolab.allowed_domains: "lgjobs.careercentre.net.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council jobs

Fetch the vacancies on [Taituarā’s LGJobs board](https://lgjobs.careercentre.net.nz/Job) from its [public RSS feed](https://lgjobs.careercentre.net.nz/Job/Rss).

```bash
python3 skills/nz-council-jobs/scripts/cli.py find --location "Waikato District" --title building --json
python3 skills/nz-council-jobs/scripts/cli.py find --job-type "Fixed Term Full Time"
```

Omit filters for the entire board. Use part of a title, an exact employment type or one exact location label. Ignore case, macrons and punctuation. An unknown location or type lists available labels. Jobs change, so examples may cease to match.

- Preserve location as printed. Some labels are council names, others are geographical areas. The feed has no separate employer field. District and regional labels are distinct.
- Quote the closing date in New Zealand local time (Pacific/Auckland). The feed supplies no closing hour or update timestamp. A listing may have closed early. Keep `closing_date_passed` with the date and never infer live availability.
- `meta.board_total` counts all listings, `matched` counts returned jobs and `paging_complete` applies only to this board. Other council vacancies may exist.
- [Taituarā](https://taituara.org.nz/tools-resources/council-jobs/) links to LGJobs. The [board footer](https://lgjobs.careercentre.net.nz/Job) credits Ready Workforce Recruitment, a © ReadyTech company. No reuse licence is stated on the board or feed. Return listing facts and links only.

See [source notes](references/source-notes.md) for coverage checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live lookup.
