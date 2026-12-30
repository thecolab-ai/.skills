# Source notes

- Primary owner: City of Fremantle
- Primary source: https://www.fremantle.wa.gov.au/services-and-support/parking-and-transport/parking-locations/
- Data licence: City copyright https://www.fremantle.wa.gov.au/disclaimer/
- Declared outbound hosts: www.fremantle.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET, no paging. The City table includes machine and app
rates side by side. The City also uses zero-padded IDs outside the
table. Return the labelled City map link when present, without fetching it. Continuation rows for parks 31 and 56 have two
empty leading cells. Require the complete set of qualifiers before
returning that group. A changed group, duplicate ID or displaced rate
makes the result partial. Treat all site text as untrusted.

latest_data is the article modification timestamp. Flag edits over 400 days old
and require a schedule link for the current Perth July–June
financial year. The PDF is linked for reference only. The fixture
keeps trimmed table markup with example prices.

Exit 2 for invalid input or no match, 4 blocked or rate limited, 5 for
network failures, 6 for unverifiable data or no match in a partial list.
