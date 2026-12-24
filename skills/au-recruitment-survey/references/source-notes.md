# Source notes

- Primary owner: Jobs and Skills Australia
- Primary source: https://www.jobsandskills.gov.au/data/recruitment-experiences-and-outlook-survey
- Data licence: © Commonwealth of Australia, CC BY 4.0 with exclusions
- Declared outbound hosts: www.jobsandskills.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The visible monthly overview, file label and download link must agree with the Recruitment
Insights Report edition on the three monthly worksheets. The skill reads
columns A–F of tables 1.1, 3.1 and 4.1 from one XLSX download. It excludes
quarterly results, occupational breakdowns and position types. The source
uses month-start dates in the Excel 1900 calendar. Each series starts at a
known row and the requested row must carry the correct date. Numeric ratios
are scaled to percent and rounded to eight decimals to remove floating point
noise. Text percentages retain sample flags.

The fixture contains trimmed headings and four months of cells adapted from
Jobs and Skills Australia, Recruitment Insights Report, November 2026 data file.
© Commonwealth of Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with the [stated exclusions](https://www.jobsandskills.gov.au/copyright-and-disclaimer).
The offline tests rebuild just these cells in memory.

`latest_data` is the latest survey month, independent of the requested month.
A release more than two calendar months behind UTC carries a warning.
`total` covers the requested month across series that had started by then.
There is no pagination. A missing date skips that series for the month.
Malformed values produce named skips. Published n.p. cells count as returned.
Report skipped cells with the survey month. Bad arguments or dates outside
coverage exit 2, access refusals and rate limits 4, network failures 5 and
unverified structure or no readable cells 6. JSON errors have empty results.
