---
name: nt-traffic-penalties
description: "Look up Northern Territory, Australia traffic fines and demerit points as published for speeding, mobile phones, licences, plates, seat belts, lights, railway crossings and unregistered vehicles. Excludes personalised penalties, court outcomes and current legal verification."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/driving/driving-offences-and-penalties/traffic-offences-and-penalties"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT traffic fines and points

NT Government pages can refuse requests from cloud servers (HTTP 403). If blocked, run the lookup from a home connection.

Run once from the skill folder to read the [NT Government summary tables](https://nt.gov.au/driving/driving-offences-and-penalties/traffic-offences-and-penalties).

```bash
python3 scripts/cli.py speeding
python3 scripts/cli.py all --search 'mobile phone' --json
python3 scripts/cli.py lights --json
```

Choose `all`, `registration`, `plates`, `licence`, `mobile`, `rail`, `belt`, `speeding` or `lights`. Optional search matches any part of an offence or section heading, ignoring case. Searching a heading can match the entire table.

Quote the full offence including vehicle and licence type or speed band in km/h, the AUD amount and demerit points exactly as shown. Keep **N/A** as printed. Registration rows have no points column and return null. Neither means zero. Give the source link, page modification date, UTC retrieval time, total and any skipped rows.

The summary page may be old. Generation time in Darwin (ACST, UTC+9:30) describes delivery only. The tables establish no effective date or current legal position. They exclude court penalties, licence consequences such as suspension and calculations from penalty units. Do not select a penalty for a person. See [source notes](references/source-notes.md).

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy) limits reproduction and reuse to fair dealing for private study, research, criticism or review, or express Creative Commons terms. No CC licence was identified for these tables.
