---
name: act-lobbyists
description: "Search the Australian Capital Territory (ACT) Register of Lobbyists by registered or trading name, ACN or ABN. Returns listed categories, business identifiers as shown and links to the Assembly profiles. No client search, activity history or determination of eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Legislative Assembly"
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
  thecolab.source_url: "https://www.parliament.act.gov.au/functions/tru/act-register-of-lobbyists/act-register-of-lobbyists-full-list"
  thecolab.allowed_domains: "www.parliament.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT Register of Lobbyists

Use the [consolidated list](https://www.parliament.act.gov.au/functions/tru/act-register-of-lobbyists/act-register-of-lobbyists-full-list)
for name fragments (case insensitive) or exact identifiers (spaces and
dashes optional). Leave at least 20 seconds between requests to the site.

```sh
python3 skills/act-lobbyists/scripts/cli.py --name Auscorporate --json
python3 skills/act-lobbyists/scripts/cli.py --number "667 068 760"
python3 skills/act-lobbyists/scripts/cli.py --number 50660359866 --json
```

- Report all matching rows with category, registered and trading names,
  ACN/ABN as shown, profile links, Assembly attribution and UTC retrieval
  time. Names on this public list can include natural persons. Do not
  collect contact details.
- This is a single undated table with no independent total. Give the
  number returned and rows read. Report `partial`, `skipped_count` and
  the skipped entries. The counts of missing numbers cover verified rows
  only. Currency is unknown. A blank field can
  mean unknown or inapplicable. The CLI matches printed identifiers
  only, including both numbers when present. It never infers an ACN
  from an ABN, validates an identifier or determines permission to lobby.
- Exit 2 means invalid input or no match in a populated register, 4 blocked or limited,
  5 unavailable and 6 changed table or no verifiable match in a partial table. On failure report
  unknown and link to the register.

The [reuse policy](https://www.parliament.act.gov.au/function/footer/reuse-policy)
allows sharing unaltered Assembly material with attribution to the ACT
Legislative Assembly for non-commercial purposes under
[CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
Check third-party rights separately. See [source notes](references/source-notes.md).

A complete header-only register exits 0 with no entries. Registration remains unknown.
