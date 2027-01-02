---
name: marlborough-gp-fees
description: "Look up New Zealand GP and urgent care consultation fees listed by Marlborough Primary Health, including age bands, Community Services Card rates, nurse and visitor fees. No quotes or eligibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "health"
  thecolab.source_owner: "Marlborough Primary Health"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.marlboroughpho.org.nz/pricing"
  thecolab.allowed_domains: "www.marlboroughpho.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough consultation fees

Run from the skill folder. Omit both filters for the complete GP and urgent care tables.
Use `--practice` for part of a published practice name and `--location` for
part of the street address or town. Both filters can apply together. Matching
ignores case, accents, quote marks and dash style.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --practice Renwick --json
python3 scripts/cli.py --practice "Urgent Care"
python3 scripts/cli.py --location Blenheim --json
```

Report NZD per consultation with the age band, fee type and all notes in the cell
and table caption. CSC means Community Services Card. Preserve Free and N/A as printed.
N/A does not establish a price or service availability. Urgent care has separate
conditions for enrolled Marlborough patients. Hours are local NZ time (Pacific/Auckland). The page gives no effective date.
Cite the URL and UTC retrieval time. Prices may have changed.

Both tables load on one page. Total counts all practice rows before filtering,
including unverified rows. Report `skipped_count` and the names or row
numbers in `skipped`. Omitted prices remain unknown.
Two complete tables with empty bodies return no listed fees. Charges remain unknown.
If only one table has rows, report the partial coverage and the missing table
from the notice. A miss in incomplete tables exits 6.
Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 network failure
and 6 unverified data. No fee is established by an error.

The [pricing page](https://www.marlboroughpho.org.nz/pricing) gives no explicit
reuse licence. The [privacy statement](https://www.marlboroughpho.org.nz/privacy)
covers site analytics. Check permission for republication. MIT covers code.
See [source notes](references/source-notes.md).

The site's robots.txt restricts /search and /api/ but does not disallow the public fee page.
