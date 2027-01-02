---
name: nz-trade-waste-fees
description: "Look up New Zealand trade waste consent, monitoring and discharge fees in Palmerston North, Tauranga and Ōtorohanga, including tanker and septic waste where listed. No domestic sewer connections, quotes or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty,manawatu-whanganui"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Palmerston North, Tauranga and Ōtorohanga councils"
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
  thecolab.source_url: "https://www.pncc.govt.nz/Council/Fees-and-charges/Trade-waste-fees-and-charges"
  thecolab.allowed_domains: "www.pncc.govt.nz,www.tauranga.govt.nz,www.otodc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Trade waste fees

Run one command from this directory. Each supports `--json`. Leave at
least 30 seconds between requests to Ōtorohanga.

```bash
python3 scripts/cli.py palmerston-north
python3 scripts/cli.py tauranga --json
python3 scripts/cli.py otorohanga
```

- Palmerston North covers monitoring, applications, annual fees,
  discharge and tanker loads. Keep descriptions, thresholds and units.
- Tauranga separates new and renewal terms, permits and consents. Report
  the additional processing hours note. Flow, suspended solids and chemical
  oxygen demand have **no unit stated** here. Never infer one.
- Ōtorohanga also accepts the macron. Keep controlled and conditional
  consents separate and distinguish septic waste from within and outside
  the district. Bylaw referrals and at-cost entries have no fixed price.

Quote the council, copyright, source URL, July–June fee year
(`latest_data`, Pacific/Auckland) and UTC retrieval time. Keep `section`,
`charge`, `fee_nzd` (NZD), `description` and the GST and processing
`conditions` together. Give `returned` out of `total`, naming and counting
`skipped` rows when `partial`. Missing charges are unknown. No calculations,
quotes or consent decisions. See [source notes](references/source-notes.md).

[Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions)
generally permits copying and adaptation under Creative Commons with
written council attribution. Exceptions and third-party rights apply.
[Tauranga](https://www.tauranga.govt.nz/terms-of-use) and
[Ōtorohanga](https://www.otodc.govt.nz/about-council/about-this-site/terms-disclaimers-copyright-privacy)
limit reuse to personal, non-commercial use. Acknowledge source and
copyright, reproduce accurately and avoid derogatory or misleading use.
Tauranga permits informational use under those limits and requires
express written permission to reproduce or reformat material on another site.
