# Source notes

- Primary owner: Australian Government Department of Home Affairs
- Primary source: https://immi.homeaffairs.gov.au/citizenship/citizenship-processing-times/citizenship-processing-times
- Data licence: CC BY 3.0 Australia with exceptions
- Declared outbound hosts: immi.homeaffairs.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
Use the dedicated processing times page. The parent overview has a different
embedded table. The dedicated page supplies its visible sections as JSON in
PageSchemaHiddenField. Only the Processing times block and pageModified
timestamp are used. Monthly dates in the application volume sections do not
establish the reporting month of the duration table.

The parser checks all five rows, the conferral row span, the period labels
and units, and the four 90th percentiles also printed in the summary.
Home Affairs updates the information monthly. A page update older than
62 days or more than one day ahead of the UTC date is rejected. This
allows a missed cycle and the Australian calendar date ahead of UTC.
