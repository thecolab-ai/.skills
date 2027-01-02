---
name: nsw-election-pay
description: "Check New South Wales, Australia 2027 state election worker pay by role. Lists early voting and office hourly rates, election day package fees, allowances and training conditions. No earnings calculation, recruitment or applications."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://elections.nsw.gov.au/about-us/work-with-us"
  thecolab.allowed_domains: "elections.nsw.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW election worker pay

Choose “State election work opportunities” under [Work with us](https://elections.nsw.gov.au/about-us/work-with-us)
and open the 2027 rates of pay and allowances page. Use only for that poll.

```bash
python3 skills/nsw-election-pay/scripts/cli.py early
python3 skills/nsw-election-pay/scripts/cli.py office --json
python3 skills/nsw-election-pay/scripts/cli.py day --json
python3 skills/nsw-election-pay/scripts/cli.py day --role "Manager 2–3" --json
python3 skills/nsw-election-pay/scripts/cli.py --role "Election Official" --json
python3 skills/nsw-election-pay/scripts/cli.py --json
```

Select early voting centres, the Election Manager's Office, election day
or all three (omit the argument). Use `--role` for a whole word or phrase
in the title. Use published ranges like `2-3` and keep the section with
each match. Keep role titles, level ranges and
column labels. Amounts are assumed AUD. Quote hourly rates with their
day group. Always include the exclusions and full package conditions for
election day roles, including the online training requirement. No estimates
of take-home pay, shift length or eligibility.

Report the commission link, printed update (zone unspecified) and UTC
retrieval time. Totals count roles across the source. When partial, name
skipped rows or tables. A missing table makes the role total unknown.
See [source notes](references/source-notes.md).

© State of New South Wales through the NSW Electoral Commission.
[Copyright and linking conditions](https://elections.nsw.gov.au/copyright)
require this notice, a [CC BY 4.0 link](https://creativecommons.org/licenses/by/4.0/)
and identification of changes. Results select roles, normalise spacing and
reformat tables. Exceptions include marks, images, personal information,
source code and third-party material. Link to the homepage or a high-level
page in a new window. Avoid implying endorsement. The robots policy allows
general access, disallows named crawlers and signals search=yes, ai-train=no
and use=reference. Check that your use is allowed.
