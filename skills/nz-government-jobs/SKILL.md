---
name: nz-government-jobs
description: "Search New Zealand government job listings on jobs.govt.nz by keyword and location. Returns vacancy titles, agencies, locations, listing and closing dates and source links. No applications, private accounts or salary estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Public Service Commission"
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
  thecolab.source_url: "https://jobs.govt.nz/"
  thecolab.allowed_domains: "jobs.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ government jobs

Run from the skill folder. Each call reads one live results page.

```bash
python3 scripts/cli.py --keywords nurse --location Auckland --json
python3 scripts/cli.py --keywords nurse --location Auckland --page 2 --json
python3 scripts/cli.py --keywords "data analyst" --location Wellington
```

Omit either filter to broaden the search. With neither filter the CLI
returns the site's general listings. Keywords use the site's search, which
can match beyond the title. Use the exact location filter from
[Find a job](https://jobs.govt.nz/jobtools/jncustomsearch.searchResults?in_organid=16563&in_jobDate=All).
A location can include several districts and the site groups some labels
under the same value, such as Wellington and Wellington - Wairarapa.

- Return the listing URL and dates. Dates are NZ calendar dates. A closing
  date gives no exact cut-off time or guarantee a listing remains open.
- Report the displayed range and total. Follow `meta.next_page` with
  `--page` and unchanged filters until `meta.complete` is true. Listings
  can shift between calls. Never claim these cover all NZ government vacancies.
- `meta.latest_data` is the latest listing date **on this page**. The site
  gives no overall refresh time. Retrieval timestamps are UTC.
- No matches, unrecognised locations and incomplete pages are errors.
  See [source notes](references/source-notes.md) for parsing details.

Under the [site copyright terms](https://jobs.govt.nz/portal/copyright.html),
the Public Service Commission's general CC BY 4.0 licence excludes job
advertisements. Reusing an advertisement requires permission from the
advertising organisation. Return facts and links only.
