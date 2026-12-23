# Funding Handbook

- Primary source: https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-4
- Authentication: none
- Last verified: 2026-12-23

One HTML document, no paging. The parser selects the named section and
checks the roles, step sequence and dated columns. It never converts an
annual salary to an hourly rate. The trimmed base table fixture uses
synthetic amounts with the Ministry's column structure.

All commands support `--json`. In meta, latest_data and page_published
refer to the page publication label. Each row has its own salary_from
NZ calendar date. Report the returned and listed row counts. On failure
the rate is unknown.

The source flags special conditions for new teachers in
[3-B-2](https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/3-b-teacher-led-services/3-b-2-education-and-care-services)
and an attestation moratorium with exceptions in
[9-6](https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/chapter-9-completing-rs7-return/9-6-attestation-certificated-teachers-salaries).
This lookup does not apply those rules.
