---
name: nz-water-connection-fees
description: "Look up NZ council water, sewer and stormwater connection and disconnection fees in Ōtorohanga and Mackenzie. Includes application, inspection and meter service fees and published quote requirements. No consumption rates, quotes or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,waikato"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Ōtorohanga and Mackenzie district councils"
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
  thecolab.source_url: "https://www.otodc.govt.nz/about-council/fees-and-charges"
  thecolab.allowed_domains: "www.otodc.govt.nz,www.mackenzie.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Water and sewer connection fees

Run one command from this directory. Both support `--json`. Leave at
least 30 seconds between requests to Ōtorohanga. Mackenzie sometimes
refuses cloud servers. Use a home connection if blocked.

```bash
python3 scripts/cli.py otorohanga --json
python3 scripts/cli.py mackenzie
```

- Ōtorohanga also accepts the macron. Keep sewer, stormwater and water
  charges separate. Preserve within/outside community, rural stock-only,
  contractor, approval, diameter and distance conditions. The other
  water charges cover special readings, pipe location and disconnection.
- Mackenzie covers Wastewater Supply applications and inspections plus
  connections, inspections, rural unit changes, meter, backflow and
  restrictor services under the water supply by meter heading. No
  stormwater schedule is returned for Mackenzie.
- Quote the council, copyright, source URL, July–June fee year
  (`latest_data`, Pacific/Auckland), page update when known and UTC
  retrieval time. Give `returned` out of `total` rows, naming and counting
  any `skipped` when `partial`. Missing charges are unknown.
- Keep `service`, `section`, `area`, `charge` and `fee_nzd` together with
  both the row conditions and GST note. Amounts are NZD. Preserve
  reinstatement, percentages and non-refundable wording. POA, quote
  and actual cost entries have no fixed amount. An application fee
  alone does not establish a connection price. No totals or eligibility
  decisions. See [source notes](references/source-notes.md).

[Ōtorohanga](https://www.otodc.govt.nz/about-council/about-this-site/terms-disclaimers-copyright-privacy)
and [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use) allow
personal non-commercial use. Acknowledge the source and copyright,
reproduce accurately and avoid misleading or derogatory use. Respect
third-party rights. Mackenzie requires written permission for commercial use.
