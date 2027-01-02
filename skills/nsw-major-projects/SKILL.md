---
name: nsw-major-projects
description: "Find NSW, Australia state significant major projects listed at Exhibition, with site, development type, council, case ID and published exhibition dates from the Planning Portal. Excludes ordinary council DAs, other stages, submissions and confirmation of eligibility or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Department of Planning, Housing and Infrastructure"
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
  thecolab.source_url: "https://www.planningportal.nsw.gov.au/major-projects/projects"
  thecolab.allowed_domains: "www.planningportal.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW major projects on exhibition

Read the [Planning Portal's Exhibition listings](https://www.planningportal.nsw.gov.au/major-projects/projects?status=Exhibition)
and the published exhibition dates on each selected project page. Ordinary
local development applications and other assessment stages are outside scope.

```bash
python3 skills/nsw-major-projects/scripts/cli.py --limit 1
python3 skills/nsw-major-projects/scripts/cli.py --limit 2 --json
```

- `--offset` skips that many listings (default 0). `--limit` verifies one to
  three projects per call (default 3). Follow `next_offset` until null.
  `total` is the portal's count and `returned` counts this response.
  `paging_complete` indicates the end of the list. The order can change
  between calls. Use case numbers to distinguish modifications.
- `location` is the portal's site label and may be a precinct or several
  addresses. `development_type` is the project page classification.
  For modifications, distinguish `main_project_number` from the listed
  application `number`. Null means the field could not be verified.
- If `partial` is true, report the skipped count and identify the unverified
  cases from `skipped`. Each has a reason and offset, plus the number and
  link when available. `consumed` includes skipped slots. Use `next_offset`
  for continuation even when fewer results came back. A final page can
  still be partial. No verified results is an error.
- Quote the case number, project link, council and published start and end
  dates. These are Sydney calendar dates (AEST/AEDT), with no inferred
  cutoff time. Submission availability is unknown. The portal gives no
  directory update time. Retrieval time is UTC.
- No submissions, document downloads, contact details or bulk indexing.

NSW Crown Copyright – Department of Planning and Environment.
[Portal terms, section 6](https://www.planningportal.nsw.gov.au/terms-and-conditions)
give CC BY 3.0 Australia for NSW Crown material unless otherwise stated.
Third-party material, material hosted elsewhere and government marks are
excluded. Results select fields and reformat dates. See
[source notes](references/source-notes.md).

Planning Portal robots.txt excludes /search/ from crawling. This lookup uses the projects listing and project pages.

The portal’s “No records available” message with a blank grid and the
Exhibition filter selected exits 0 at offset zero. Later offsets exit 2.
