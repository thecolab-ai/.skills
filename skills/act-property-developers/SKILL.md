---
name: act-property-developers
description: "Check Australian Capital Territory property developer register entries by business or trading name, licence number, ABN or ACN. Returns listed status, expiry, conditions and regulatory action text. Excludes builder licences, director searches, compliance verdicts and project approvals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/f43m-3jzy"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT property developer licences

Read Access Canberra's [Property Developers Public Register](https://www.data.act.gov.au/d/f43m-3jzy) snapshot. Check a published business or trading name, property developer licence number, Australian Business Number or Australian Company Number.

```bash
python3 skills/act-property-developers/scripts/cli.py --licence 11201111190
python3 skills/act-property-developers/scripts/cli.py --name "Shaw Building" --json
python3 skills/act-property-developers/scripts/cli.py --acn "625 050 848" --json
```

Choose one filter. Names match fragments ignoring case and repeated whitespace. Use `--licence` or `--abn` for exactly 11 digits, `--acn` for nine. Spaces are optional. These are separate fields. Missing identifiers and trading names can prevent a match.

Report the business name, licence number, published status, expiry, full conditions and regulatory text together with the source and snapshot time. Preserve any qualifications and the parties mentioned. [ACT Planning](https://www.planning.act.gov.au/professionals/regulation-and-responsibilities/property-developers-licensing-scheme) explains that regulatory action may concern an associated entity. Unknown fields or a failed search establish nothing about compliance or licence requirements. The lookup excludes director lists, addresses for service, associated entity lists, building licences and project approvals.

- JSON `results` contains the selected register fields. `term_of_licence` is the expiry date in Canberra. `meta` contains the source URL, snapshot update (`latest_data`), UTC retrieval time, register size, match count and paging completeness.
- Exit 2 indicates invalid input or no match in a populated register. A verified empty register exits 0 with no results and licensing status unknown. Exit 3 indicates missing time zone, 4 blocked, 5 network failure and 6 an unverifiable register. Python 3.10+ and Australia/Sydney time zone data are required.

Credit ACT Government and Access Canberra for the filtered and reformatted register. The [ACT copyright notice](https://www.act.gov.au/copyright) generally permits reuse of government content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with exceptions including third-party content. The dataset metadata gives no separate licence. Check authorisation for excluded material. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
