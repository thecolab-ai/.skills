---
name: nz-takeovers
description: "Search New Zealand Takeovers Panel transactions by company, other party, year or transaction type. Find takeover offers, schemes of arrangement, shareholder meetings, dates, exemption flags and transaction pages. Coverage has gaps and does not establish deal outcomes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Takeovers Panel"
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
  thecolab.source_url: "https://www.takeovers.govt.nz/transactions/transactions-register"
  thecolab.allowed_domains: "www.takeovers.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Takeovers Panel transactions

Search the [Transactions Register](https://www.takeovers.govt.nz/transactions/transactions-register)
from the repository root. Start with a company or offeror name. Use the
transaction page link for context and any available documents.

```bash
python3 skills/nz-takeovers/scripts/cli.py --query Bremworth --json
python3 skills/nz-takeovers/scripts/cli.py --year 2026 --type full
python3 skills/nz-takeovers/scripts/cli.py --query Shift4 --type "Scheme of arrangement" --json
```

With no filters the CLI returns the full published listing in source order.
Combine filters to narrow results. The case-insensitive substring in
`--query` matches the company or other party. Use a register category
(e.g. `Takeover offer`), subtype (`Partial`) or exact label for `--type`.
`--year` uses the listed NZ calendar date and reports excluded undated
matches in `meta.undated_excluded`.

- Quote the date as listed. It can refer to an offer opening or meeting.
  Do not infer completion, current status or an outcome. The exemptions
  field repeats the Panel's Yes/No label.
- Report `matched`, `total`, `partial` and any `skipped` rows. The Panel
  flags gaps in historic transactions and documents. An empty register exits 6.
  No matching row in a fully read, populated register (exit 2)
  applies only to the searched listing. Blank dates and parties are unknown.
- [Source notes](references/source-notes.md) describe date coverage and retrieval.

The [Panel's copyright policy](https://www.takeovers.govt.nz/copyright-policy)
states Crown copyright under CC BY 4.0 unless otherwise indicated.
Attribute the Takeovers Panel. Logos, emblems, trade marks, design elements,
photography and imagery require permission. Third-party material can have
separate restrictions.
