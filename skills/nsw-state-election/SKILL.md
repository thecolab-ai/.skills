---
name: nsw-state-election
description: "Look up a New South Wales Legislative Assembly district at the 2023 state election. Returns the elected candidate, first preferences, final distribution of preferences, exhausted votes and informal ballots. Excludes later by-elections, current members and Legislative Council results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "NSW Electoral Commission"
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
  thecolab.source_url: "https://pastvtr.elections.nsw.gov.au/SG2301/LA/results"
  thecolab.allowed_domains: "pastvtr.elections.nsw.gov.au,elections.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Legislative Assembly election, 25 March 2023

Read one district from the [NSW Electoral Commission archive](https://pastvtr.elections.nsw.gov.au/SG2301/LA/results)
with Python 3.10+ and public internet access.

```bash
python3 skills/nsw-state-election/scripts/cli.py Balmain --json
python3 skills/nsw-state-election/scripts/cli.py Ryde
python3 skills/nsw-state-election/scripts/cli.py "South Coast" --json
```

Use a complete 2023 district name, ignoring case. Report the candidate
marked elected and retain the recount indicator. Results refer to the
general election only. Current representation and later by-elections are
outside scope.

The distribution of preferences table gives first preferences and final
continuing votes. Percentages use only votes still in the count. Keep
exhausted formal votes separate from informal ballots. Excluded candidates
have null final votes and percentages. Do not substitute an indicative
two-candidate count or a two-party comparison.

JSON uses the provenance envelope. One result contains the full district
count and all its candidates. The metadata includes the index and report
URLs, candidate count and UTC retrieval time. The archive gives no time
zone for its last change timestamp. Unknown districts exit 2, access
refusals 4, network failures or scheduled archive downtime 5 and inconsistent reports 6.
See [source notes](references/source-notes.md).

© State of New South Wales through the NSW Electoral Commission.
Figures selected and reformatted. The [copyright notice](https://elections.nsw.gov.au/copyright)
permits commercial and non-commercial use of covered material under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with attribution,
licence link, changes identified and no implied endorsement. It excludes
personal information, third-party material, branding, media, source code,
separately restricted content and material on other sites. Check permission
for this separate results archive and candidate names before reuse.
