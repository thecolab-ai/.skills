---
name: au-political-parties
description: "Search Australia’s federal AEC register of political parties and branches by name or abbreviation. Find registration dates, parent parties, parliamentary party flags, registered logo status and election funding preferences. Excludes state registers, applications, contacts, financial returns and election results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Electoral Commission"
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
  thecolab.source_url: "https://www.aec.gov.au/Parties_and_Representatives/party_registration/Registered_parties/"
  thecolab.allowed_domains: "www.aec.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian federal register of political parties

Run from the repository root. This site refuses some cloud servers,
sometimes with HTTP 404. Run it from a home connection in that case.

```bash
python3 skills/au-political-parties/scripts/cli.py --json
python3 skills/au-political-parties/scripts/cli.py --search "Australian Greens"
```

Search uses a case-insensitive substring of the listed name, registered
abbreviation or parent name. Full stops in initials and brackets around
branch names are optional. Search for "(NT)" or "N.T." to match the
initials as a word. A bare "nt" also matches inside words such as Centre.
A parent name can bring back its branches.
Null abbreviations are unlisted. Keep each branch's date and parliamentary
party flag separate. A flag gives no seat count.

Use `is_branch` to distinguish a branch whose parent name is unreadable.
`registered_logo` indicates whether the register shows a logo.
`wishes_to_receive_election_funding` is the party's stated preference.
It gives no payment amount or evidence of receipt. Null means unknown.

Quote the AEC snapshot date, registration dates as printed calendar dates,
UTC retrieval time, source URL and totals. Report any warnings, skipped
entries and gaps in branch coverage. No match in a snapshot cannot prove
deregistration. See [source notes](references/source-notes.md).

[Australian Electoral Commission copyright](https://www.aec.gov.au/footer/Copyright.htm)
specifies © Commonwealth of Australia 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise noted. Exclusions include the Coat of Arms, AEC logos,
maps and third-party material. Attribute the AEC and note the selection
and reformatting of fields. Do not imply endorsement.

An empty Details array exits 6 even when the publication dates agree. Registration status remains unknown.
