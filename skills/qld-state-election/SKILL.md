---
name: qld-state-election
description: "Look up a Queensland, Australia electoral district at the 26 October 2024 state general election. Returns the declared winner, candidate first preferences, final two counts, formal and informal votes. No by-elections, current membership or seat projections."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "government"
  thecolab.source_owner: "Electoral Commission of Queensland"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://resultsdata.elections.qld.gov.au/SGE2024-declared_candidates.json"
  thecolab.allowed_domains: "resultsdata.elections.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland state general election, 26 October 2024

Supply the full 2024 district name. Case and spaces do not affect matching.

```sh
python3 skills/qld-state-election/scripts/cli.py Algester --json
python3 skills/qld-state-election/scripts/cli.py Noosa
python3 skills/qld-state-election/scripts/cli.py "South Brisbane" --json
```

- Report the declared winner and party, declaration date, first preferences
  and final votes as separate figures. All counts are votes. Final votes
  refer to the actual last two candidates, who can belong to any party.
  A null final count means eliminated. Null ballot party means the count
  file leaves that field blank. The declaration can identify an independent
  and can give a longer name than the ballot.
- This is a fixed historical election. No current membership, by-elections,
  projections, swings or polling booth data. Cite the Electoral Commission
  of Queensland (ECQ) and link the [results site](https://results.elections.qld.gov.au/SGE2024/).
  Give the UTC retrieval time and count dates in Brisbane (AEST, UTC+10).
  `latest_data` is the later of the two district count updates.
- The CLI checks all 93 declaration records for coverage and reads two
  unpaged district files. Exit 2 means invalid input or unknown district,
  4 blocked or limited, 5 unavailable and 6 changed or inconsistent data.
  Report unknown if the lookup fails.

The [ECQ disclaimer](https://www.ecq.qld.gov.au/disclaimer) says the
material is for information only and makes no accuracy or completeness
warranty. © Electoral Commission of Queensland. All rights reserved.
No open reuse licence identified. Check permission before redistribution.
See [source notes](references/source-notes.md).
