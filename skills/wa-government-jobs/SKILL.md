---
name: wa-government-jobs
description: "Search Western Australian government job adverts by keyword for agency, listed location, employment types, displayed closing time in AWST and the original job link. Excludes closed-job search, applications and applicant tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "jobs"
  thecolab.source_owner: "Government of Western Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://search.jobs.wa.gov.au/jobs/search"
  thecolab.allowed_domains: "search.jobs.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA Government Jobs

Search the [public job board](https://search.jobs.wa.gov.au/jobs/search).
[robots.txt](https://search.jobs.wa.gov.au/robots.txt) disallows automated access to this path; check that your use is allowed.
Allow at least five seconds between requests.

```bash
python3 skills/wa-government-jobs/scripts/cli.py exmouth
python3 skills/wa-government-jobs/scripts/cli.py broome --json
python3 skills/wa-government-jobs/scripts/cli.py broome --page 2 --json
```

- Enter one search phrase of up to 100 characters. The site's keyword
  search includes related matches. Report the listed location even when
  it differs from the query. A talent register or pool can be one advert.
- Each request returns one page of up to 20 adverts. Report `meta.total`
  and `meta.returned`. Use `meta.next_page` until null. Listings can move
  between pages as jobs change.
- `listed_closing_awst` is the card's displayed time in Western Australia
  (UTC+8 all year). It can be a placeholder. For example, a pool showing
  2049 may accept applications on an ongoing basis. Check the linked advert
  before quoting a deadline. `listed_time_passed` compares that field with
  UTC retrieval time. The site gives no overall update date or guarantee
  of availability. Never infer that applications are open.
- Invalid input or an explicit no-results page exits 2, blocked access 4,
  network errors 5 and incomplete or changed pages 6.

© Government of Western Australia, as credited in the
[search footer](https://search.jobs.wa.gov.au/jobs/search).
No reuse licence was identified there. Commercial reuse rights are unknown.
The fixture is synthetic. See [source notes](references/source-notes.md).

`scripts/test_contract.py` runs offline and `scripts/smoke_test.py` includes a live request.
