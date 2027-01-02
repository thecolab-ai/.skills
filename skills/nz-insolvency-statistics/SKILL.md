---
name: nz-insolvency-statistics
description: "Look up monthly New Zealand bankruptcy adjudications, No Asset Procedure (NAP) and Debt Repayment Order (DRO) application figures by July to June year from the Insolvency and Trustee Service. No names, case searches or company liquidations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Insolvency and Trustee Service"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics"
  thecolab.allowed_domains: "www.insolvency.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ insolvency procedure statistics

Read the [Insolvency and Trustee Service monthly tables](https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics).
Run from this skill directory. Allow at least five seconds between requests
under the [site crawl delay](https://www.insolvency.govt.nz/robots.txt).

~~~bash
python3 scripts/cli.py bankruptcy 2026 --json
python3 scripts/cli.py bankruptcy 2026 --court Whāngārei --json
python3 scripts/cli.py nap 2025
python3 scripts/cli.py dro 2017 --json
~~~

Use the July start year from 2013, or a range like 2025/26 or 2025–2026.
The 12 month slots run from July through the following June on the NZ
calendar. Each command reads one complete page.

- bankruptcy gives national counts from **Monthly bankruptcy figures**.
  Keep the source labels separate. Debtor applications overlap the Sub-total.
  The Total row also covers separate Deceased estate and Partnership rows.
  The service's cumulative series can differ. Use `--court` with a full
  High Court label for that row alone. Preserve the printed spelling.
  These rows do not establish the debtor’s residence. An entirely blank
  court row has no latest_data and means all months are unknown.
- nap and dro give Accepted and Rejected counts from the No Asset Procedure
  and Debt Repayment Order statistics pages respectively. They are application
  outcomes. No company liquidation, person or case search.
- Cite the page URL, page_updated and UTC retrieval time. latest_data is the
  last month with a figure **within the selected year**. Reporting can lag.
  State months_with_data out of 12. Blanks, including future months, are
  unknown (null). Any blank in the selected counts or totals sets partial.
- Report skipped_count and skipped names. A damaged national row leaves
  null counts. A damaged application month is omitted. Read month labels
  directly and check returned against total.
- published_totals are printed totals for that table, potentially part-year.
  Always report any totals_differ_from_visible_months warning. These columns
  differ from the sum of visible months. Do not silently substitute a sum.
  If `totals_comparison_incomplete` is true, a skipped application month
  prevented comparison. Report the printed totals without claiming agreement.
- Exit 2 means invalid procedure or year, 4 blocked or rate limited, 5 network
  failure and 6 changed, incomplete or unverifiable data.

[ITS copyright](https://www.insolvency.govt.nz/copyright-privacy-policy-and-disclaimer)
allows free personal or in-house reproduction of these statistics. Use the
most recent version accurately, acknowledge the Insolvency and Trustee Service
and Crown copyright, and avoid offensive, deceptive or misleading use.
This permission excludes public notices, registers and third-party material.
Do not assume commercial redistribution rights. See [source notes](references/source-notes.md).
