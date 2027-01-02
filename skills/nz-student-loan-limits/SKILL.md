---
name: nz-student-loan-limits
description: "How much you can borrow on a New Zealand Student Loan through StudyLink: the maximum weekly living costs, course-related costs for books, laptops and equipment, the pilot training fee cap, the establishment fee, and the lifetime 7 EFTS limit with its published extensions. Also the wording of each loan rule and the 1 April living costs change. Not for Student Allowance rates, hardship payments, loan balances, repayments, interest or working out what one person will get."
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
  thecolab.source_url: "https://www.studylink.govt.nz/products/a-z-products/student-loan/index.html"
  thecolab.allowed_domains: "www.studylink.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Student Loan limits

Reads StudyLink's public Student Loan pages and returns the published maximums with StudyLink's own sentence, the
page it came from and the date that page last changed. Amounts are NZD.

```bash
python3 skills/nz-student-loan-limits/scripts/cli.py limits
python3 skills/nz-student-loan-limits/scripts/cli.py limits --component living-costs --json
python3 skills/nz-student-loan-limits/scripts/cli.py limits --component efts
python3 skills/nz-student-loan-limits/scripts/cli.py adjustment --year 2025
python3 skills/nz-student-loan-limits/scripts/cli.py rules compulsory-fees
python3 skills/nz-student-loan-limits/scripts/cli.py rules efts --find "Doctorate"
```

- `limits` gives every published limit, or only the parts named with `--component`: `living-costs`,
  `course-related-costs`, `compulsory-fees`, `establishment-fee`, `efts`. Repeat the option for more than one.
- `adjustment` gives the living costs maximum set on one 1 April, from StudyLink's yearly notice (2025 onwards).
- `rules` gives the wording of one page: `overview` (who can get a loan), `living-costs`, `course-related-costs`,
  `compulsory-fees` or `efts`. `--find` keeps the sections that mention a phrase.

## Reading the answer

- Always say what the amount is per. Living costs are per week, course-related costs are per Student Loan account
  (generally 52 weeks), the pilot training cap is per 1 EFTS, and the establishment fee is one-off.
- `amount: null` for compulsory course fees means that no dollar limit is published. It does not mean zero or unlimited.
- Pass on `meta.restrictions` with any living costs or course-related costs figure. Students aged 55 or older,
  part-time or on a benefit get only part of the loan. `conditions` holds the rules that narrow one limit.
- `effective_from` is set only when the latest 1 April notice gives the same figure as the living costs page.
  If they differ, `meta.warnings` gives both. Quote both.
- `meta.partial: true` means something is not in the answer. `meta.missing` and `meta.unavailable` say what. Say so.
- `page_modified` is the date StudyLink last changed that page. Some limits have stood for years, so an old date is normal.
- `Request Rejected` from StudyLink's firewall is reported as blocked (exit 4). Try again later.

Do not work out what one person will get. The Student Allowance paid at the away-from-home rate ($333.38 in 2026) is a
different payment from loan living costs ($333.48 in 2026). For IRD repayments from overseas use
`nz-overseas-student-loans`, and for study-break payments use `nz-student-hardship-rates`.

Page structure, wording checks and limits of the parser are in [source notes](references/source-notes.md).

## Terms

Material is © Crown copyright, Ministry of Social Development, licensed
[CC BY 4.0 International](https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html).
Attribute the Ministry of Social Development. The licence excludes logos and images, which this skill does not return.
