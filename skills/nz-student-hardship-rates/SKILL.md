---
name: nz-student-hardship-rates
description: "StudyLink student hardship payment rates in New Zealand: how much Jobseeker Support Student Hardship (the summer or study break benefit for students) and the student Emergency Benefit pay a week, after and before tax, for single students by age, sole parents and couples. Also the published tables of how much earnings reduce it, and the wording of the rules on who can get it, the stand-down and the 18-19 parental income test. Not for Student Allowance, Student Loan, other Work and Income benefits, applications or working out what one person will get."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "finance"
  thecolab.source_owner: "StudyLink, Ministry of Social Development"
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
  thecolab.source_url: "https://www.studylink.govt.nz/products/rates/jobseeker-support-student-hardship-rates.html"
  thecolab.allowed_domains: "www.studylink.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ student hardship rates

Reads StudyLink's public pages for Jobseeker Support Student Hardship, the weekly payment for students on a study break
of more than three weeks. StudyLink pays the student Emergency Benefit at the same rates. Amounts are NZD per week.

```bash
python3 skills/nz-student-hardship-rates/scripts/cli.py rates
python3 skills/nz-student-hardship-rates/scripts/cli.py rates --situation "single 20-24" --json
python3 skills/nz-student-hardship-rates/scripts/cli.py rates --situation partner
python3 skills/nz-student-hardship-rates/scripts/cli.py deductions --household single
python3 skills/nz-student-hardship-rates/scripts/cli.py deductions --household couple --income 300 --json
python3 skills/nz-student-hardship-rates/scripts/cli.py rules hardship --find "stand-down"
python3 skills/nz-student-hardship-rates/scripts/cli.py rules parental-test
```

- `rates` gives every published rate. `--situation` takes words from StudyLink's own headings, which are in
  `meta.situations`. Ages must be written as in the heading, such as `18-19`.
- `deductions` gives the three published income deduction tables with the rule printed above each one:
  `--household single`, `single-with-children` or `couple`. `--income` keeps the printed row for that weekly income
  before tax, or the printed rows on either side of it.
- `rules` gives the wording of one page: `hardship` (who can get it, assets, first payment), `break`, `income` (what to
  declare and when), `parental-test` (ages 18 and 19), `emergency-benefit`, `shared-care` or `health-condition`.
  `--find` keeps the sections that mention a phrase.

## Reading the answer

- Give both figures or name the one used: `after_tax` is paid in the hand and `before_tax` is the gross rate.
- For couples, `paid_to` separates the total for both partners from the amount for each partner. Never add them.
- `before_tax: null` on the hospital rate means that StudyLink does not publish it.
- Pass on `notes`. Every rate can reduce because of income.
- Deduction tables are StudyLink's estimate. When `match` is not `exact`, quote the neighbouring printed rows and the
  rule. Do not fill in a figure between them. For couples the income is joint and the deduction is from each benefit.
- The deduction page has been unchanged since March 2025 while the rates changed later. `meta.warnings` says so. The
  current rates page and product page still link to it.
- `meta.partial: true` means a row or table could not be read. `meta.skipped` names it. Say so.
- `latest_data` is the date StudyLink last changed the page. A rates page older than the last 1 April adjustment gets a
  warning.
- `Request Rejected` from StudyLink's firewall is reported as blocked (exit 4). Try again later.

Do not say whether someone qualifies or what they will be paid. For other benefits use `winz-rates-nz`, for loan living
costs `nz-student-loan-limits`, and for holiday pay dates `nz-studylink-deadlines`.

Page structure and parser limits are in [source notes](references/source-notes.md).

## Terms

Material is © Crown copyright, Ministry of Social Development, licensed
[CC BY 4.0 International](https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html).
Attribute the Ministry of Social Development. The licence excludes logos and images, which this skill does not return.
