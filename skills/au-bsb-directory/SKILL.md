---
name: au-bsb-directory
description: "Australian BSB lookup from AusPayNet's monthly directory. Find an exact six-digit Bank State Branch code, owner abbreviation, branch label, directory address, merger references and payment stream flags. No account verification, payment routing or opening hours."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Payments Network Limited"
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
  thecolab.source_url: "https://auspaynetbsbpublic.blob.core.windows.net/bsb-reports/BSBDirectoryFullIncludingNPP.txt"
  thecolab.allowed_domains: "auspaynetbsbpublic.blob.core.windows.net,auspaynet.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian BSB directory

Use only the six-digit BSB. Never ask for an account number or other customer details.

```bash
python3 skills/au-bsb-directory/scripts/cli.py 062000 --json
python3 skills/au-bsb-directory/scripts/cli.py 012-003
```

Return the BSB, owner code, name, address or referral, locality, state and four-digit postcode as listed.
Preserve merged or closed labels and referral text. Do not follow referrals or treat an entry as evidence
of branch services, account validity or a payment route. The flags identify listed streams (paper,
electronic, high value, real time). [AusPayNet cautions](https://auspaynet.com.au/BSBLinks)
that absence of N does not rule out NPP reachability. AP+ BRDT is the authoritative source for that.

Quote the effective date (`meta.latest_data`), report number, source URL and retrieval time (UTC).
The creation time has no stated zone. The [full file](https://auspaynet.com.au/BSBLinks-PEHN)
updates monthly on the first NSW business day. This checks every record and reports the full count.
Missing entries mean unknown. See [source notes](references/source-notes.md) for checks and exits.

© Australian Payments Network Limited (AusPayNet). See [Website Terms of Use](https://auspaynet.com.au/terms)
section 1. Local viewing and informational non-commercial printing only. Keep complete unaltered pages
with attribution and full notice. Obtain prior written consent for other reuse including commercialisation
unless permitted by law. MIT covers the code only.

AusPayNet’s robots.txt excludes /search/. The directory uses a separate storage host whose robots.txt returned HTTP 400.
