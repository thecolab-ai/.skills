---
name: au-treasury-tenders
description: "Australian Government Treasury Bond, Indexed Bond and Note tender results since 2020. Find bid counts and amounts, coverage, accepted yields, coupons, weighted average issue yield, amounts allotted and settlement dates by tender number or latest published auction. Excludes syndications and current market prices."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Office of Financial Management"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.aofm.gov.au/data-hub"
  thecolab.allowed_domains: "www.aofm.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Treasury tender results

Run with Python 3.10+ and Australia/Sydney time zone data from the repository root.

```bash
python3 skills/au-treasury-tenders/scripts/cli.py bonds TB1728
python3 skills/au-treasury-tenders/scripts/cli.py indexed TIB192 --json
python3 skills/au-treasury-tenders/scripts/cli.py notes 49/26 --json
python3 skills/au-treasury-tenders/scripts/cli.py bonds
```

Choose the instrument and optionally the tender number. Use TB plus digits
for bonds, TIB plus digits for indexed bonds and NN/YY for notes. Copied labels
such as `"Green Bond/TB1728"` and `"TB 1456"` also work. Notes accept `1/26` for `01/26`. Without a number, report all lines for the latest tender date in
that instrument's [AOFM Data Hub](https://www.aofm.gov.au/data-hub) workbook.

Keep each maturity and ISIN separate. Report the date held, settlement date,
amounts **in AUD**, coverage as a ratio and weighted average **issue** yield
in percent. Distinguish the accepted yield range from the weighted average
and the bond coupon. Separate bid counts (received, successful, accepted in
full) from bid amounts. Use the published ratio. AOFM attributes differences between
amounts offered and allotted to RBA take-up or rounding. Distinguish indexed
issues from nominal ones. These are historical tender results. Do not infer
market prices, returns or a recommendation.

Only tenders held since 1 January 2020 are covered. Exclude syndications,
switches and buybacks. The latest published tender can lag actual auctions.
Flag a latest tender more than 30 days old. Dates are Australian calendar
dates without times, checked against Sydney today. Retrieval is UTC.
`total` counts readable qualifying maturity lines and `returned` counts matches.
If partial, give `skipped_count` and the affected worksheet rows in `skipped`.
An entry can identify a whole row or omitted fields on a returned line.
Treat missing bid counts, yield bounds or coupons as unknown. If a date
held is unreadable or in the future, a numbered lookup can still return
verified lines with an unknown latest date. A latest lookup then fails.
One index page and one complete XLSX per call. See [source notes](references/source-notes.md).

© Commonwealth of Australia. Credit the Australian Office of Financial
Management and identify filtering and reformatting. [AOFM copyright](https://www.aofm.gov.au/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for the Commonwealth Coat of Arms, AOFM logo, trademarks and third-party
material. Do not imply Commonwealth endorsement.

AOFM robots.txt excludes /search/ and /index.php/search/, which this command avoids.
