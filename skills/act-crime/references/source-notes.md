# Source notes

- Primary owner: ACT Policing
- Primary source: https://police.act.gov.au/crime-statistics
- Data licence: Copyright, no open licence identified for this download
- Declared outbound hosts: police.act.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the monthly spreadsheet link on the crime statistics page.
Read the first worksheet, Offence Statistics. PROMIS, Autocite and the
ACT Policing Fatal Register supply the source date above each table.
Month labels indicate when an activity was reported. Traffic Statistics
and Family Violence Statistics worksheets are outside this lookup.

Require consistent area tables, release dates, report months and labels.
Check the selected month only. Complete rows and columns must reconcile
with their totals. For unreadable counts, identify the affected cells,
check that readable counts do not exceed their totals and still require
district totals to sum to the ACT total. Never fill gaps by subtraction.
Warn for releases over 62 days old. Reject future dates and require the latest report
month to be one or two calendar months before that release date.

The fixture keeps two months of aggregate numbers and labels from the
ACT and Other Areas tables dated 2 December 2026. The test synthesises
a balancing district. No full workbook or individual records are bundled.
The [disclaimer](https://police.act.gov.au/disclaimer) explains limits on
accuracy and completeness.

The robots.txt exclusions for system paths and amber alerts leave the statistics page and workbook accessible.
