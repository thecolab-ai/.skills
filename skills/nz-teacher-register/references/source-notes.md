# Source notes

- Primary owner: Teaching Council of Aotearoa New Zealand
- Primary source: https://teachingcouncil.nz/en/find-a-registered-teacher
- Data licence: No open licence identified for the public search.
- Declared outbound hosts: teachingcouncil.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public page reads a GET array from /api/salesforce/integration/teacher-registrations using searchType=name with surname and optional firstname, or searchType=registration with reg. LAT adds lat=true. A broad search may return HTTP 500. Prefer a known number. Query terms appear in request URLs. The CLI normalises apostrophes and dashes. A spaced retry records both initial_source_url and source_url. Results are never merged.

Return only the six fields in the public results table. Certificate expiry is a calendar date with no time of day. The comparison uses Pacific/Auckland. The fixture keeps the public response structure with synthetic identities, dates and notes.

Like the website, the CLI pages locally. Cancelled records can have a null certificate expiry. Preserve the category and leave the expiry and date comparison unknown. Null annotations display as no notes shown.

Skip malformed records, mismatched names or numbers and every occurrence of a repeated number. Report the one-based source positions and mark the answer partial. A number lookup requires a unique exact match or a confirmed empty array. Sort readable records by surname, first name and registration number. Total counts the returned array, which has no independent server total. paging_complete means this page contains the whole response. No cache. Results may change between calls.

Exit 2 covers invalid searches and pages past the end, 4 blocked requests, 5 network failures and 6 changed or inconsistent data.

An empty register response on page 1 succeeds (exit 0). Registration status remains unknown.
