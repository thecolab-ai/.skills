---
name: nt-licence-fees
description: "Read Northern Territory, Australia driver and rider licence fees for tests, learners, provisional licences, open renewals, replacements and licence history. Keeps validity periods and conditions. No personal quote or registration charges."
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
  thecolab.source_url: "https://nt.gov.au/driving/licence/fees/driver-and-rider-licence-fees"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT driver and rider licence fees

Run from the skill folder to read the [NT Government schedule](https://nt.gov.au/driving/licence/fees/driver-and-rider-licence-fees).

```bash
python3 scripts/cli.py open
python3 scripts/cli.py learner --json
python3 scripts/cli.py lock --json
```

Choose `open` for issue or renewal by validity period, `learner` for learner, provisional and restricted rider charges, `test` for theory and DriveSafe, `replacement` for replacements and amendments, `age` for evidence of age or `history` for search fees. Use `lock` for the alcohol ignition lock application and subsidy table. Use `all` for all these groups. Excludes taxi and commercial passenger fees on a linked page.

Keep the exact item including age, licence and surrender conditions. Give validity period where stated, amount in AUD, fee kind, page date, retrieval time in UTC and link. When reporting lock amounts, quote the conditions in `meta.lock_conditions`. Distinguish application fees, supplier costs and subsidies. Preserve NIL, included and monthly wording. No eligibility decisions or calculated totals.

The page modification date may be old. Effective dates and current charges are unknown. Page generation in Darwin time (ACST) is separate. Access can intermittently return HTTP 403. A blocked request cannot establish a fee.

[NT Government copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy) restricts reproduction and reuse to fair dealing for private study, research, criticism or review, or express Creative Commons terms. No CC licence was identified for this schedule. See [source notes](references/source-notes.md).
