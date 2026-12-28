# Source notes

- Primary owner: 7-Eleven Australia Pty Ltd
- Primary source: https://www.7eleven.com.au/offers.html
- Data licence: Personal use in Australia only. All rights reserved.
- Declared outbound hosts: www.7eleven.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET, no account, cookies, app or store selection. The campaign cadence
is unknown. Parse only the tiles between Current offers in-store and New in-store.
Some other page headings and their conditions differed during verification.
Each tile must have its own matching terms ID, paragraph text and one Valid to
date in DD.MM.YYYY. Keep the source wording alongside the ISO end date.
The fixture uses the trimmed HTML structure with fictitious offer text.

JSON uses meta (URL, owner, UTC retrieval, licence, Sydney date, AUD, total
cards before local filtering, returned count and paging_complete for this
section) and results. An intact empty section returns a partial result for an
unfiltered listing. Unverifiable cards are skipped when other cards can be
checked. A search without a match in an empty or partial section exits 6.
Errors exit 2 for invalid queries or no match in a complete populated section,
4 for access blocks or rate limits, 5 for network errors and 6 for missing or
unrecognised sections, pagination or unverifiable data.
