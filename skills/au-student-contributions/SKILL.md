---
name: au-student-contributions
description: "Look up Australia's maximum student contribution amounts for Commonwealth supported places (CSPs) by field and funding cluster. StudyAssist figures in AUD per EFTSL, including grandfathered rates. No personal fee or HECS-HELP calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Australian Government Department of Education"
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
  thecolab.source_url: "https://www.studyassist.gov.au/financial-and-study-support/commonwealth-supported-places/student-contribution-amounts"
  thecolab.allowed_domains: "www.studyassist.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian student contribution maximums

Read the [StudyAssist funding tables](https://www.studyassist.gov.au/financial-and-study-support/commonwealth-supported-places/student-contribution-amounts)
from this directory with Python 3.10+ and network access. Some overseas
connections time out. Try an Australian connection if that happens.

```bash
python3 scripts/cli.py --field Psychology
python3 scripts/cli.py --cluster 4 --table standard --json
python3 scripts/cli.py --field Law --table grandfathered
python3 scripts/cli.py --json
```

Search field groups by case-insensitive substring. `maths` matches
Mathematics and `&` matches “and”. Combine with a funding
cluster (`1` to `4`) and table (`standard` or `grandfathered`). With no
filters the command returns both tables for the published year.

- Give the effective date (`latest_data`), which can be next January,
  and the maximum AUD per EFTSL (equivalent full-time student load).
  Include the table, cluster and entire field group. A single cluster
  can contain multiple amounts. A course can span different clusters.
- Quote the grandfathering conditions when showing grandfathered amounts.
  These figures cover Commonwealth supported places. They do not determine
  eligibility, actual fees, study load, loan repayments or a course total.
- Include the source URL, page update date, UTC retrieval time, returned
  and total rows and any skipped groups. No match covers readable rows only.
  Exit 2 means invalid input or a verified filter miss, 3 missing time zone data,
  4 blocked, 5 unavailable and 6 changed data.

Australian Government Department of Education, © Commonwealth of Australia.
[CC BY 4.0 with exclusions](https://www.education.gov.au/copyright).
Extracted and reformatted. Exclusions include third-party content, logos,
the Commonwealth Coat of Arms, trade marks, images, photographs and marked
exceptions. The [terms of use](https://www.education.gov.au/using-site/terms-use)
prohibit selling or modifying the site and framing or reformatting its
materials on another website. MIT covers the code.
See [source notes](references/source-notes.md).

If skipped rows could hide a match, the lookup exits 6.
