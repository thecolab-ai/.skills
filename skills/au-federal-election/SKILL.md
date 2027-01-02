---
name: au-federal-election
description: "Look up Australia's 2025 federal election House of Representatives results by electorate or state. Use for winners, parties and two-candidate preferred vote counts by vote type, excluding Senate, by-elections and current MPs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://results.aec.gov.au/31496/Website/HouseDownloadsMenu-31496-Csv.htm"
  thecolab.allowed_domains: "results.aec.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian House of Representatives results for 2025

Use the AEC's final two-candidate preferred (TCP) count to see who was
elected and the votes each finalist received after preferences. This is
a historical election result. It cannot establish current membership or
return first preferences, Senate results or a two-party preferred count.

Run from the library root with Python 3 and no key.

```bash
python3 skills/au-federal-election/scripts/cli.py results --division Bradfield --json
python3 skills/au-federal-election/scripts/cli.py results --state ACT
python3 skills/au-federal-election/scripts/cli.py results --json
```

Choose one exact division name (case insensitive) or a state or territory
abbreviation (ACT, NSW, NT, QLD, SA, TAS, VIC, WA). Omit both to list all
150 divisions. An unknown division or code is an error. Add `--json` for
`meta` and `results` via `scripts/provenance.py`.

Each division lists both candidates, elected first, with party, TCP votes
and counts of ordinary, absent, provisional, pre-poll and postal votes.
Use the AEC's `elected` flag. The party is the one on the election return.
Keep the year and TCP basis in any answer.
See [source notes](references/source-notes.md) for field meanings and cross-checks.

One [AEC download](https://results.aec.gov.au/31496/Website/HouseDownloadsMenu-31496-Csv.htm)
covers all divisions without paging. The CLI checks final phase, seat counts,
pairs and vote totals before filtering. Metadata reports total and matched
divisions. `latest_data` is the CSV Generated timestamp (time zone unstated).
Retrieval time is UTC. Some networks receive HTTP 403. Treat exit 4 as
blocked, 5 as unavailable and 6 as invalid source data.

## Reuse and verification

Australian Electoral Commission, © Commonwealth of Australia 2017.
[AEC copyright](https://www.aec.gov.au/footer/Copyright.htm) applies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
noted, excluding the Commonwealth Coat of Arms, AEC logos and maps, and
third-party content. Attribute the original and identify changes. Do not
imply AEC endorsement or affiliation. The Bean fixture trims the CSV
and replaces candidate names and IDs. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live check.
