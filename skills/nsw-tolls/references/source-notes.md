# Source notes

- Primary owner: State of New South Wales
- Primary source: https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/tolling/toll-costs-by-road
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the 13 road sections and 26 tables on one page. Require both class
definitions for class-based pricing and the all-vehicle statement for
Harbour crossings. Validate column titles, the M2 point sets, the number
of time bands and each section's expected number of price components.
The fixture retains titles and tables and omits unrelated page content.

latest_data is dcterms.date (the visible Last updated date), a calendar date. Flag pages over
90 days old. Page edits need not update tolls. Individual prices are
undated. Omit a section with withdrawn or incomplete prices, naming it
in the warning. Fail if no matching prices can be verified. Exit 2 covers no match or invalid input, 4 blocked requests or
rate limits, 5 network failures and 6 changed or incomplete responses.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.
