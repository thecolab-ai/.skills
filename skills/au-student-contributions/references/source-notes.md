# Source notes

- Primary owner: Australian Government Department of Education
- Primary source: https://www.studyassist.gov.au/financial-and-study-support/commonwealth-supported-places/student-contribution-amounts
- Data licence: © Commonwealth of Australia. CC BY 4.0 with exclusions.
- Declared outbound hosts: www.studyassist.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET, two unpaginated tables. The annual standard table
heading gives the effective date. Both maximum amount column headings
must match that year and specify EFTSL. Preserve the continuing student
conditions and the separate page update date. No independent total or
fixed release schedule. Warn on past schedules and reject dates beyond next year or
future updates using Australia/Sydney. Dates are calendar dates.

Return repeated funding clusters as separate field groups. Ignore HTML comments.
Quarantine inline hidden rows, unreadable rows and duplicate field groups within a table and mark the
result partial. The [source](https://www.studyassist.gov.au/financial-and-study-support/commonwealth-supported-places/student-contribution-amounts)
fixture retains selected rows and essential headings from each table.

© Commonwealth of Australia. Australian Government Department of Education.
Extracted and trimmed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Copyright exceptions](https://www.education.gov.au/copyright) apply.

If skipped rows could hide a match, the lookup exits 6.
