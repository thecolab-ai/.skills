---
name: nz-kernel-funds
description: "Check New Zealand Kernel Wealth fund returns after fees at 0% PIR, management fees and inception dates by fund. Covers published three-month, one-year, three-year and five-year performance. No index performance, rankings, advice or personal tax calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Kernel Wealth Limited"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://kernelwealth.co.nz/funds"
  thecolab.allowed_domains: "kernelwealth.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kernel fund returns and fees

Use [Kernel Wealth’s fund overview](https://kernelwealth.co.nz/funds).
The results are for the funds. A separate index series can differ.

```bash
python3 skills/nz-kernel-funds/scripts/cli.py
python3 skills/nz-kernel-funds/scripts/cli.py --fund "Global 100" --json
```

Omit `--fund` for the whole table. Name matching accepts substrings,
optional Kernel and Fund wording, and forms like `S&P500 hedged`.
`Hedged` excludes Unhedged. Preserve the exact name and hedging label
on each match. Treat `description` as the publisher's overview.
Report the fund link, inception date, performance date (`meta.latest_data`),
table URL and UTC retrieval timestamp separately.

- Percentages are decimal strings in JSON. Kernel assumes a 0% prescribed
  investor rate (PIR), reinvested distributions and returns after fees.
- Three- and five-year performance and management fees are annual rates.
  An N/A cell becomes null with `partial` true. Leave it unknown.
  The performance date does not establish a fee change date.
- Past performance cannot predict future returns. Do not rank funds,
  adjust for a personal tax rate or give investment advice.
- Report `meta.skipped_count` and `meta.skipped` for unverifiable rows.
  These count towards the table total. An unmatched search with skipped
  rows is inconclusive and exits 6.

© Kernel Wealth Limited. [Terms, section 11](https://kernelwealth.co.nz/terms-and-conditions)
allow personal access, download, viewing and printing. Other uses require
written permission unless allowed by law. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.
