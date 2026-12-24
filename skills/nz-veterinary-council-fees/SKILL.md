---
name: nz-veterinary-council-fees
description: "Look up New Zealand Veterinary Council registration fees, annual practising certificate (APC) fees by practising year, non-practising fees and document charges with and without GST. No applications or refunds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Veterinary Council of New Zealand"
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
  thecolab.source_url: "https://vetcouncil.org.nz/Web/Web/2.Resources/Fees.aspx"
  thecolab.allowed_domains: "vetcouncil.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Veterinary Council fees

Read [VCNZ fees](https://vetcouncil.org.nz/Web/Web/2.Resources/Fees.aspx)
from this directory. All options accept `--json`.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --section apc --item "Full year" --json
python3 scripts/cli.py --section registration --item overseas
```

- Use `--section apc` for all listed practising years, `registration` for applications and `other` for maintenance and documents. The optional `--item` substring ignores case.
- Give the full label and both NZD prices with their GST basis. Preserve the APC practising year (April to March, Pacific/Auckland). The discount cutoff omits its year. Never assume a discount is available. The registration and other fee tables give no effective date. Page update date unknown.
- Include the URL, retrieval time (UTC) and matches out of all fee rows on this single page. If partial, name the skipped rows as unknown. No applications, eligibility decisions, refunds or totals payable.
- Invalid input or no match exits 2, blocked access 4, network failure 5 and unverifiable schedules 6.

The [Council page](https://vetcouncil.org.nz/Web/Web/2.Resources/Fees.aspx)
states © VCNZ – All Rights Reserved. No open licence identified. MIT covers
the code only. See [source notes](references/source-notes.md).
