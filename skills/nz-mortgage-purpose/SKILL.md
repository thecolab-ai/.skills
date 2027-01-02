---
name: nz-mortgage-purpose
description: "Look up New Zealand mortgage commitments by purpose, month and loan-to-valuation band in RBNZ C33. Returns loan counts and NZD millions for property purchases, changes of lender, top-ups and other lending. No drawdowns, mortgage rates or borrower profiles."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of New Zealand"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-purpose"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Residential mortgage lending by purpose

Read [Reserve Bank C33](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-purpose) from the repository root.

```bash
python3 skills/nz-mortgage-purpose/scripts/cli.py --purpose refinancing
python3 skills/nz-mortgage-purpose/scripts/cli.py --month 2024-11 --json
```

Omit `--month` for the latest available month or pass YYYY-MM from January 2017.
Omit `--purpose` for every group or choose one of the following.

- `total` covers all purposes.
- `purchases` includes buying and building.
- `refinancing` means a change of lender, including switches from non-bank lenders.
- `top-ups` covers increases on existing mortgages.
- `other` (also `"Other commitments"`) includes all loans involving bridging finance. C33 does not
  give a separate bridging amount or count.

You can also pass the Bank's purpose labels, such as `--purpose "Changes in loan provider"`.
JSON rows include the workbook IDs `nzd_million_series` and `committed_loans_series`.

Registered banks report committed loans. Counts can overlap across purposes.
These figures do not measure unique borrowers, completed purchases or drawdowns.
Use the published total. Amounts in NZD millions round independently, including to zero.
Each group gives the total and the split above 80% loan-to-valuation ratio (LVR)
and at or below 80%. Never add a total to its components.

Quote the month, publication date (`meta.latest_data`, New Zealand), workbook URL
and UTC retrieval timestamp separately. Figures may be revised.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

Missing or invalid observations are null and named in the notice. Check
`meta.partial`, `missing_count` and `missing_series` for gaps in the selected
figures. A selection without readable figures fails.
