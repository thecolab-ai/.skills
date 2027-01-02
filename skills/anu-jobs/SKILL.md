---
name: anu-jobs
description: "Find Australian National University jobs in Australia and overseas by title and see classifications and closing dates. Read an ANU advert link for location, posting time, salary package and contract terms where published. Public adverts only, no applications or confirmation of availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "The Australian National University"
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
  thecolab.source_url: "https://jobs.anu.edu.au/jobs/search"
  thecolab.allowed_domains: "jobs.anu.edu.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ANU jobs

Read The Australian National University's [public job board](https://jobs.anu.edu.au/jobs/search)
for personal, non-commercial use. [ANU copyright](https://www.anu.edu.au/copyright)
permits unaltered copies of ANU-owned material for that use with acknowledgement.
Attribute ANU, retain notices and obtain permission for other uses. Do not copy
advert descriptions or contact details.

The board sometimes returns an empty page to cloud servers. Try a home connection.

Run from this directory. Leave at least five seconds between invocations.
The second example reads one public advert. Use its exact `slug` or full
HTTPS advert URL from the board, without query parameters.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --job anu-talent-register-canberra-act-act-australia --json
```

Add `--title` and a case-insensitive substring to the first command for local
filtering. Report all categories, classifications and employment types. The
board includes registers and overseas roles. `total` counts adverts before
filtering, `returned` counts matches. Paging waits five seconds between pages.
When `partial` is true, report `skipped_count` and the adverts in `skipped`.
Each detail lookup includes the reference and locations. Use `classification`,
`salary_package` and `terms` only when present. These come from labelled lines
at the top of the advert. A null value means unknown.

Cite the URL and UTC retrieval time. The board has no update timestamp
(`latest_data` is null). For one job this field is its UTC posting time.
Report visible closing labels as printed. A date alone has no known cutoff
time. Past-date flags compare with the Canberra calendar (Australia/Sydney).
Detail times use the displayed AEST or AEDT, including for overseas jobs.
A null deadline is unknown. A register may be old, and structured expiry can
differ from the displayed deadline. Check the original advert before relying
on any cutoff. Availability is unknown. See [source notes](references/source-notes.md).

ANU robots.txt requests five seconds between requests and restricts search queries and API paths, which this skill avoids.

A verified empty listing exits 0. No jobs listed. Confirm vacancies with ANU.
