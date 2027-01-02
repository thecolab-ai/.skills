---
name: nz-waikato-wellington-jobs
description: "Search Waikato and Victoria University of Wellington vacancies by title, location, summary or workplace. Check a listed job ID for posting times, schedule and role type. Excludes applications, internal positions and other universities."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,wellington"
  thecolab.category: "jobs"
  thecolab.source_owner: "University of Waikato and Victoria University of Wellington"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://elhs.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/jobs"
  thecolab.allowed_domains: "elhs.fa.ap1.oraclecloud.com,ejye.fa.ap1.oraclecloud.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waikato and Wellington university vacancies

Choose the [University of Waikato](https://elhs.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/jobs)
or [Victoria University of Wellington](https://ejye.fa.ap1.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/jobs).
Run from this directory. Use a current job number from the chosen board.
Example IDs can leave the public list.

```bash
python3 scripts/cli.py waikato --json
python3 scripts/cli.py wellington --find pukenga
python3 scripts/cli.py wellington --keyword "part-time" --json
python3 scripts/cli.py wellington --id 1010448 --json
```

- Omit filters for all listings. Use `--find` for title or primary location
  fragments. Use `--keyword` to include the employer’s short summary and
  workplace too. Both ignore case, macrons, quote and dash styles.
  Keyword matches cover published snippets only. A schedule may be missing.
- Report the summary alongside the board’s primary location when they
  disagree. A university’s board can include overseas roles. The ID option
  reads a listed posting for its schedule, requisition type, workplace
  and exact external posting times where available.
- Quote the university, job number, ad link, dates and UTC retrieval time.
  The list's date-only fields have no stated zone. Detail timestamps are
  converted to Pacific/Auckland with the UTC offset. A null means unknown.
  The list may omit an end date even when the detail supplies one.
- Posting dates describe the board. Confirm application instructions in
  the ad. No guarantee of availability or exact application deadlines.
  No login, applications, private jobs or personal contact details.
- Report `returned` versus `total` listings. When `partial`, identify skipped
  records and any unverified preview fields in `meta.field_issues`. A damaged
  preview can still have a verified job title and ID.
  See [source notes](references/source-notes.md).

Credit the respective university. No open licence was identified for
these Oracle-hosted boards. Check permission before redistributing.
[Waikato's notice](https://www.waikato.ac.nz/copyright-and-disclaimer/)
requires written permission for resale or redistribution of material
from its own university servers.
[Wellington's notice](https://www.wgtn.ac.nz/site-info/copyright) allows
accurate, unmodified non-commercial reproduction of its website material
with source and owner acknowledgement, avoiding misleading or derogatory
use. Commercial or third-party reuse requires permission.

A verified empty board exits 0. Current vacancies remain unknown.
