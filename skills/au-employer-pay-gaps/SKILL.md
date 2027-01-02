---
name: au-employer-pay-gaps
description: "Look up Australian employer and corporate group gender pay gaps from WGEA by reporting name or employer ABN. Returns average and median gaps for base salary and total remuneration for the latest two published reporting years, plus workforce composition and remuneration by quartile for the latest year. Excludes individual pay and equal pay assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Workplace Gender Equality Agency"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.wgea.gov.au/publications/employer-gender-pay-gaps-report"
  thecolab.allowed_domains: "www.wgea.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australia’s employer gender pay gaps

Read the spreadsheet linked from the [WGEA Employer Gender Pay Gaps Report](https://www.wgea.gov.au/publications/employer-gender-pay-gaps-report).
Run from this directory.

```bash
python3 scripts/cli.py --name "Australian Postal Corporation"
python3 scripts/cli.py --abn 16009661901 --json
python3 scripts/cli.py --name "I-Telerad"
```

Search both worksheets by case-insensitive reporting name substring.
Trading names may differ. Use an exact 11-digit ABN with or without spaces to
select one employer. Omit both filters to read the full tables.

- Quote the reporting name, **employer or corporate group**, sector,
  employee range and ABN where present. A group can include subsidiaries
  too small to appear individually. The same name can occur in both tables
  with different results. Keep their figures separate.
- `gaps_pct` gives the published percentage gaps for each reporting year.
  Identify average or median and base salary or total remuneration.
  Positive values favour men and negative values favour women. These
  differences across the workforce do not establish whether people
  receive equal pay for comparable work. See the [WGEA guide](https://www.wgea.gov.au/learn/gender-pay-gaps-Australia-data-clues).
- For the latest year, `workforce` gives the share of women in each pay
  quartile and overall (`women_pct`), with each band's average total
  remuneration in AUD, annualised to full-time equivalent and rounded
  by WGEA to the nearest thousand. These averages cover the entire band.
  Employer rows also give ANZSIC industry division and class. If the
  workforce headings or figures cannot be verified, report the relevant
  `workforce_warnings`. Affected rows keep their verified gaps and return
  null for `workforce`.
- Blank cells return null, including where comparison is unavailable.
  Keep zeros and negative figures as printed. Commonwealth public and
  private reporting timelines differ. The 2024-25 release first includes
  CEO remuneration and average gaps for Commonwealth public employers.
- Report the publication date, reporting year, UTC retrieval time, any
  stale warning, returned count, total rows, repeats and skipped rows.
  A partial result covers only the readable entries. See the
  [source notes](references/source-notes.md).

Credit **© Commonwealth of Australia**, Workplace Gender Equality Agency.
Link to the spreadsheet and the [WGEA Data Explorer](https://www.wgea.gov.au/data-explorer/)
for employer statements. WGEA requests the Explorer link in media coverage.
The [copyright and disclaimer](https://www.wgea.gov.au/copyright-and-disclaimer)
apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) excluding
the Commonwealth Coat of Arms, agency logo and third-party material.
This lookup selects columns, converts fractions to displayed percentages
and combines identical results for the same reporting entity.

WGEA’s robots.txt excludes /search/ but allows the report page and spreadsheet.

A search with no readable match and skipped workbook rows exits 6. The annual report requires current figures.
