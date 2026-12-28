# Source notes

- Primary owner: Australian High Commission, New Zealand (Department of Foreign Affairs and Trade)
- Primary source: https://newzealand.embassy.gov.au/wltn/passportfees.html
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: newzealand.embassy.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET for the two tables. No pagination or retrieval of payment
forms. Preserve each printed currency column, age band, validity and document
condition. Check that the component amounts agree with the printed totals in
both currencies before filtering. Match each group by its own label and
require adjacent surcharge and total rows. Skip the whole document for
a missing amount, inconsistent total or changed condition. Return other
verified documents with the names and count of skipped documents.
The fixture removes styling and links.

No update schedule is promised. Reject future dates in Pacific/Auckland and warn about earlier calendar years. See SKILL.md
for attribution and licensing.

Exit 2 for invalid input, 4 for refusal or throttling, 5 for fetch errors
and 6 for unverifiable data including a requested document that could
not be verified, a changed
table structure or uncertain currency headings.
