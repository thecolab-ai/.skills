# Social housing waiting list data

- Primary source: https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/social-housing-waiting-list-data.html
- Authentication: none
- Last verified: 2026-12-27
- © State of New South Wales (Department of Communities and Justice). [Copyright and disclaimer](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Follow one current workbook link by full report label. DCJ can redirect
`/content/dam/dcj/dcj-website/documents/` to `/documents/` with the same
subdirectories and filename. For an earlier period, match one date-only label.
When both sections use just the month and year, identify zone files by
`by-allocation-zone` in the filename. Reject ambiguous links. Never substitute
the latest report. The HTML label, worksheet heading and HOMES/EDW footer
must agree on the month end for zones or quarter end for medians.
Local age warnings apply after 75 days for monthly zone counts or 150 days
for quarterly medians. They allow publication lag and are independent of
any DCJ timetable. The default robots group permits both paths.

The September 2025 zone sheet has named zones with all three counts blank
and some totals marked `<5`. Preserve these as unknowns and suppression
markers. Skip rows pairing a numeric total with a suppressed category.
Never calculate a missing count from the other cells.

Read XLSX cell addresses so blanks cannot shift a general count into priority. Require a final NSW row, coverage notes and contiguous allocation zones. Match the median sections by district name, check both dates, omit incomplete pairs and display months to one decimal place as in the workbook. The June 2026 archive retains more digits internally than the September release. The fixture selects November 2026 zone rows and September 2026 district rows, with blank worksheet lines omitted. The tests rebuild minimal workbooks.
