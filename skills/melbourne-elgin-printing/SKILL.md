---
name: melbourne-elgin-printing
description: "Look up Elgin Printing prices in Carlton, Melbourne, Australia. Read A4 and A3 copy rates, poster and plan printing, scanning, binding, laminating and finishing fees with quantity bands, minimums and GST notes. No quotes, totals or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Elgin Printing Melbourne"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://elginprinting.com.au/print-and-copy-prices/"
  thecolab.allowed_domains: "elginprinting.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Elgin Printing

Read the [print and copy price sheet](https://elginprinting.com.au/print-and-copy-prices/)
for Elgin Printing in Carlton, Victoria. Omit the section to list all services.

```bash
python3 skills/melbourne-elgin-printing/scripts/cli.py --json
python3 skills/melbourne-elgin-printing/scripts/cli.py --section colour
python3 skills/melbourne-elgin-printing/scripts/cli.py --section finishing --json
```

Other sections are bw, plans, posters, wire, perfect, laminating and scanning.

- Cite the source URL, UTC retrieval time and page revision with its printed
  offset. Rate effective dates are unknown. All sections appear on one page.
  Counts are sections before and after filtering, plus returned_rows.
- Quote AUD and preserve cents (c), size, paper, quantity, per-side wording,
  minimum charges, file output, setup fees and restrictions. Where +GST is
  stated, GST is extra. Elsewhere the tax treatment is unknown.
- Show section warnings. For example, the colour bands 2001-3000 and 3000+
  overlap at 3,000. Keep both when present. Do not select one rate, calculate
  totals or assume a blank minimum is zero. No quotes, uploads or orders.
- Unknown section exits 2, access block 4, network failure 5 and changed or
  incomplete sheets 6. If a single grid is unreadable, other sections
  remain available. Report partial, skipped_count and skipped_sections.
  Requesting an unreadable section alone exits 6. Respect retry_after when supplied.

© Elgin Printing Melbourne. All rights reserved. No open licence or commercial
reuse permission identified. See [source notes](references/source-notes.md).
