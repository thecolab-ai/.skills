# Source notes

- Primary owner: Australian Maritime Safety Authority
- Primary source: https://www.amsa.gov.au/vessels-operators/ship-registration/list-registered-ships
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.amsa.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Fetch the public list page and follow only its dated complete-list XLSX link
on www.amsa.gov.au. The page labels length in metres. Dates are day-first
without a stated time zone. Use Australia/Sydney for the local calendar check.
No regular publication cadence stated. Reject future dates and warn for workbooks
older than 60 days as a precaution. See SKILL.md for terms.

Read fixed XML members in memory, without extracting files or evaluating
formulas. Verify the Export sheet, table and worksheet dimensions, headers,
row references and official number uniqueness. Missing IMO cells and blank
or zero completion years are unknown. The fixture stores selected real cells
as JSON and tests rebuild the required XLSX parts in memory.

Exit 2 for invalid queries, pages beyond the end or unmatched queries in a populated register, 3 for missing zone data, 4 for
blocked or throttled requests, 5 for fetch errors and 6 for unverifiable data.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.

A header-only register exits 0 on page one when the worksheet and table bounds agree and both sets of headers match. Registration remains unknown.
