---
name: nz-bcito-fees
description: "Look up BCITO New Zealand construction apprenticeship fees by trade for non-commercial use. Returns the published first-year, later-year and strand tables where listed. No total cost, payments or enrolment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "BCITO Limited"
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
  thecolab.source_url: "https://bcito.org.nz/find-a-trade/"
  thecolab.allowed_domains: "bcito.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BCITO apprenticeship fees

Run from the skill folder. List [trade pages](https://bcito.org.nz/find-a-trade/),
then use a slug or full trade name for that page’s qualification, duration
and Apprentice Fees tables. Names allow “&” or “and” and variations in
case, accents, quotes and dashes. Use an exact slug if ambiguous.

```bash
python3 scripts/cli.py
python3 scripts/cli.py carpentry
python3 scripts/cli.py concrete --json
python3 scripts/cli.py tiling --json
```

- Quote the trade, headline prices and table rows in order. Preserve strand
  qualifiers, including “each”, and both year columns. Null or a dash means
  a blank or unreadable cell, never zero. Use `list_items` to distinguish
  bulleted options in a subject. Duration is the trade page range in years.
- Check `meta.partial`, disclose every issue and report `skipped_count` and
  `skipped` for unreadable trade cards or rows. Headlines can disagree with
  the table. At verification Tiling and Architectural Aluminium Joinery
  also differed from the [annual schedule](https://bcito.org.nz/pricing/).
  Present conflicting values as unconfirmed. The CLI reads trade pages only.
- Figures are NZ dollars. Trade tables have no stated date or GST basis.
  These are published listings only. Do not infer current charges or total
  cost. A separate schedule covers off-job training. Cite the source URL
  and UTC retrieval time.

© BCITO Limited. [Website terms](https://bcito.org.nz/tees-and-cees/)
prohibit commercial exploitation. Credit BCITO, source and copyright,
reproduce accurately without modification, and avoid misleading or
derogatory use. Branding, design, media and third-party material are
excluded from this permission. See [source notes](references/source-notes.md).
