# Source notes

- Primary owner: Australian Maritime Safety Authority
- Primary source: https://www.amsa.gov.au/about/regulations-and-standards/index-marine-notices
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.amsa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for both tables. Validate section headings, column order,
notice numbers across both sections and same-site document paths.
Unverified links are reported as unknown fields on the affected notice.
The fixture trims rows and link attributes. No documents are downloaded.

No regular update cadence is specified. Read the index's Last updated date
and reject future dates against the Australia/Sydney calendar (AEST/AEDT).
AMSA gives no time or zone for that date. Keep the date and uncertainty
visible regardless of age. Use the attribution in SKILL.md.

Exit 2 for invalid input or a confirmed filter miss on populated listings, 3 for missing zone data, 4 for refusal
or throttling, 5 for fetch errors and 6 for unverifiable listings or
no verified match when rows were skipped.

AMSA robots.txt excludes /search/ and requests at least 10 seconds between requests, including across runs.

A blank table exits 6 even when the other table has notices. An inconclusive miss due to skipped rows or missing search categories exits 6.
