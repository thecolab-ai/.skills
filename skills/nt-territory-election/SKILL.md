---
name: nt-territory-election
description: "Look up a Northern Territory, Australia division at the 2024 Territory election. Read NTEC’s elected candidate, first preferences, successive distribution counts, quota, formal and informal votes. Excludes separate TCP tallies, current membership and by-elections."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "government"
  thecolab.source_owner: "Northern Territory Electoral Commission"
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
  thecolab.source_url: "https://ntec.nt.gov.au/elections/past-elections/legislative-assembly/2024-territory-election/results"
  thecolab.allowed_domains: "ntec.nt.gov.au,nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Territory election results

Look up one of the 25 Legislative Assembly divisions at the 24 August 2024 election.
Pass the division name, quoting multiple words. Use `--help` for the names.
Run from the library root.

```bash
python3 skills/nt-territory-election/scripts/cli.py Nightcliff --json
python3 skills/nt-territory-election/scripts/cli.py Karama
python3 skills/nt-territory-election/scripts/cli.py Mulka --json
```

Return one division per request. Each entry in `counts` gives the progressive votes
for every candidate after that count. Count 1 shows first preferences. Later counts
name the candidate excluded in that round. Read `elected` from the official result.
Use the final distribution for this series only. NTEC's separate two candidate
preferred tally can differ, as in Karama. The skill omits that tally.

`enrolled` counts electors. Formal, informal and total counted are ballot counts.
Quota is in votes. There is no paging. `latest_data` is the division page modification
time in ACST (UTC+09:30 year round). Individual tables may have earlier timestamps.
Retrieval is in UTC. These historical figures exclude by-elections and subsequent
membership changes.

Invalid divisions exit 2. A refusal or rate limit exits 4, network failure 5 and
incomplete or inconsistent counts 6. Some NTEC archive links can return HTTP 403.

## Rights

© NT Electoral Commission. [NT Government copyright terms](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse apart from permitted fair dealing for private study,
research, criticism or review, or express licensing. No commercial reuse permission
is assumed. Link to the [official results](https://ntec.nt.gov.au/elections/past-elections/legislative-assembly/2024-territory-election/results)
and check permission before reproducing material.

See [source notes](references/source-notes.md) for cross-checks and URL coverage.

The election host returned 404 for robots.txt. The NT government’s search exclusion does not affect division pages.
