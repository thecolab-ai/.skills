---
name: nz-volunteer-roles
description: "Browse New Zealand volunteer roles on Volunteers.org.nz by keyword, region, team suitability and regular, flexible or one-off commitment. Returns organisation, title and direct listing. No sign-ups, confirmed vacancies or verified event years."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Volunteers.org.nz (PurposeTech)"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://volunteers.org.nz/opportunities"
  thecolab.allowed_domains: "volunteers.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand volunteer roles

Read one page of the [Volunteers.org.nz directory](https://volunteers.org.nz/opportunities).
Use this for published roles, organisations and commitment types across New Zealand.
No account access, applications, vacancy confirmation or calendar of upcoming events.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --region Otago --page 2 --json
python3 scripts/cli.py --commitment one-off
python3 scripts/cli.py --keyword remote --json
python3 scripts/cli.py --team-friendly --json
```

Use a full region from the site's picker (including Nationwide or Remote) and
optionally combine with `--commitment regular`, `flexible` or `one-off`. Both
ignore case, macrons, apostrophes and dash style. The directory receives
`--keyword` as entered and controls how it matches roles and organisations.
Use public search terms only. Remote as a region can miss remote work listed
elsewhere. Search for `remote` separately. Use `--team-friendly` for the
“Teams welcome” badge. False in `teams_welcome` means no badge shown.

A page has at most 24 listings. Report page and total matches. Follow
`meta.next_page` with the same filters until null for more results. Only a
single-page response has `paging_complete` true. Results can move or repeat between pages. The total is the site count,
not a verified count of distinct roles. Each row’s `region` preserves its printed
location, which can be a town outside the region picker.
If `meta.partial` is true, report `skipped_count` and the listing paths in
`skipped`. These cards count towards the published total.

Keep each listing's link and the source and UTC retrieval time. The directory
has no update date. `date_label` is the printed day and month or null. No year,
time or zone is supplied. Past events can still appear. Do not infer future
dates or that a role is open. Confirmed empty searches succeed. Exit 2 means invalid input, 4 blocked
or rate limited, 5 network failure and 6 unverifiable markup or incomplete results.

[PurposeTech terms](https://purposetech.io/terms) sections 5.1 and 7 restrict
access and copying for account or content users to authorised material necessary
to use the service. PurposeTech and licensors retain platform rights and customers
retain their data. No open licence identified. Check permission for reuse.

See [source notes](references/source-notes.md) for parsing and fixture details.

The site’s robots.txt excludes /api/ and leaves the public opportunities listing accessible.
