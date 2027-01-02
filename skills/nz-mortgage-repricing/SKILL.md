---
name: nz-mortgage-repricing
description: "Look up outstanding New Zealand bank mortgage balances by month, floating or fixed rate, and time until next repricing for owner-occupiers, investors and business loans secured by homes. Excludes rate quotes and individual mortgages."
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-fully-secured-by-residential-mortgage"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ mortgage repricing

Look up monthly balances in [Reserve Bank S33](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-fully-secured-by-residential-mortgage)
from December 2004 for totals and December 2016 for detailed repricing.
Omit the month for the latest release.

```bash
python3 skills/nz-mortgage-repricing/scripts/cli.py
python3 skills/nz-mortgage-repricing/scripts/cli.py --group investors --month 2024-11 --json
python3 skills/nz-mortgage-repricing/scripts/cli.py --group total --month 2004-12 --json
```

- Select `--group total` for all loans fully secured by residential
  mortgages, including business loans. Use `owner-occupiers`, `investors`
  or `business` for a breakdown with eight fixed-rate time bands. The
  corresponding property use headings also work. Use single quotes in a
  shell to preserve the dollar sign in `'Owner occupier property use ($m)'`.
  Before December 2016
  only total, floating and fixed balances are available. Identify these
  as estimates from the earlier survey.
- Quote the month and NZD millions. Floating includes offset loans.
  Each fixed band gives outstanding principal by time until next rate
  reset. The first band runs from one day through three months. No
  band on a total row means all durations. Avoid double counting.
- Retain the Bank’s totals. Rounding can affect sums. Disclose missing
  balances as unknown and report `partial`. The Bank can revise figures.
  Check the [series breaks](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s33/s33-mortgages-by-repricing-series-breaks.pdf)
  before comparing months.
- Cite the workbook URL, NZ publication date (`meta.latest_data`) and UTC
  retrieval time. These balances do not predict future rates.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
