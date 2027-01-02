---
name: nz-mortgage-borrowers
description: "Look up New Zealand monthly residential mortgage commitments by borrower type and loan-to-valuation ratio (RBNZ C31). Counts and NZD millions for first home buyers, other owner-occupiers, investors and business purposes since August 2014. Excludes interest rates and compliance assessments."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-borrower-type"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New residential mortgage commitments by borrower type

Read [Reserve Bank C31](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-borrower-type) from the repository root.

```bash
python3 skills/nz-mortgage-borrowers/scripts/cli.py --borrower first-home
python3 skills/nz-mortgage-borrowers/scripts/cli.py --month 2024-11 --borrower investors --json
```

Omit `--month` for the latest month available. Use YYYY-MM from August 2014.
Omit `--borrower` for all groups or select `total`, `first-home`, `other-owners`, `investors` or `business`.
The filter also accepts C31 labels such as `"Other owner-occupiers"` and the abbreviation `FHB` for first home buyers.

- Quote the reporting month, publication date (`meta.latest_data`, New Zealand), workbook URL and UTC retrieval timestamp separately.
- Registered banks report finalised offers of new residential mortgage loans and increases to existing loans. Counts are committed loans. A borrower may have multiple loans. These figures do not measure unique buyers, completed sales or amounts drawn down.
- Values are NZD millions rounded independently. A zero value can reflect rounding. Preserve the published totals. Report any missing cells listed in the partial notice and keep unknown amounts or counts separate from zero.
- In JSON, `amount_series` and `count_series` identify the two workbook columns for each result. `missing_count` and `missing_cells` cover the whole selected month before borrower filtering.
- Each group has a total and a split at 80% loan-to-valuation ratio (LVR). Investors also have separate splits at 70% and 60%. Never add overlapping bands or add totals to components. The statistical borrower categories differ from LVR compliance definitions.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
