---
name: au-council-grants
description: "Look up current and upcoming Australian council grant and sponsorship rounds on the Sydney, Melbourne, Brisbane, Adelaide and Perth city SmartyGrants portals. Read published submission dates and local time zones. No applications or eligibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,wa"
  thecolab.category: "government"
  thecolab.source_owner: "Australian city councils via SmartyGrants"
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
  thecolab.source_url: "https://cityofsydney.smartygrants.com.au/"
  thecolab.allowed_domains: "cityofsydney.smartygrants.com.au,melbourne.smartygrants.com.au,brisbane.smartygrants.com.au,cityofadelaide.smartygrants.com.au,perth.smartygrants.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian city council grant rounds

Run one city per request from this directory. The other city arguments are
`sydney`, `brisbane` and `perth`.

```bash
python3 scripts/cli.py melbourne --json
python3 scripts/cli.py adelaide
python3 scripts/cli.py "Brisbane City Council" --find "Lord Mayor’s Central"
```

The full council name also works. `--find` matches all search words as
title substrings in any order, ignoring case, accents, quotes and dash styles.
The total covers the full index before filtering. A missed title on a
populated index is an error.

Read the entire public SmartyGrants index for the named **city council**.
It may include registrations and other non-grant rounds. It excludes other
councils in the metro area and any funding published elsewhere. Cite the
round link and quote the submission lines, including any “end of day”
qualification. Do not infer eligibility, remaining funds or a closing date
from a programme year. A null closing line means the index gives no deadline.

The single page groups current and upcoming rounds. JSON includes the group,
title, opening and closing text and link, plus the index URL, publisher, UTC
retrieval time, total and paging completion in `meta`. No index update date
is stated. Use the printed Australian time zone for each date. Sydney and
Melbourne use AEST/AEDT, Adelaide ACST/ACDT, Brisbane AEST and Perth AWST.
Report the count and names of skipped stale, inconsistent or unreadable
rounds. An empty section is named. Unexpected index markup, pagination
or a list with only unreadable rounds
fails the lookup. Some cloud requests receive an intermittent HTTP 403.
Try a home connection. A failed request leaves availability unknown.

## Reuse

[SmartyGrants](https://www.smartygrants.com.au/) (all rights reserved).
No common open licence is stated. Check permission before redistribution
or commercial reuse. [Adelaide's copyright notice](https://www.cityofadelaide.com.au/copyright/)
limits its own website's print allowance to one personal, non-commercial copy
and treats linked sites separately. Melbourne links to a
[copyright notice](https://www.melbourne.vic.gov.au/pages/copyright.aspx)
whose terms could not be verified.

See [source notes](references/source-notes.md) for all five portal links.
