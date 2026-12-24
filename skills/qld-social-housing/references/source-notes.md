# Source notes

- Primary owner: Queensland Department of Housing and Public Works
- Primary source: https://www.data.qld.gov.au/dataset/social-housing-register
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public CKAN API uses three GETs. Select the most recent matched CSV
and explanatory notes pair by snapshot date from package_show. Request
an exact DataStore count with limit=0. Read only grouped application
counts and sums of people via datastore_search_sql. No user text enters
SQL. Apply the council filter locally after checking the whole result.
The group totals must cover the exact register count, including inactive
applications. The query checks for missing or nonpositive person counts.
No individual records are returned.

Warn on registers over 185 days old. Reject future dates, missing notes, new
categories and incomplete totals. A verified zero count exits 0 with no results. A council missing
from a populated register exits 2, access refusals
4, connection faults 5 and changed or inconsistent data 6. The register
notes warn of changes to systems and coding in 2019–20.

The CC BY 4.0 fixture trims the September 2026 metadata and aggregate
response to Brisbane and Gold Coast. Counts of resources and applications
in the test envelope refer to this subset. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live statewide check.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
