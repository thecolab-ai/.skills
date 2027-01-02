# Source notes

- Primary owner: Public Service Commission Te Kawa Mataaho
- Primary source: https://www.publicservice.govt.nz/publications
- Data licence: CC BY 4.0 unless a document says otherwise (https://www.publicservice.govt.nz/terms-and-conditions-copyright)
- Declared outbound hosts: www.publicservice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30 (3,207 documents, newest 23 December 2026)

## Search form

GET with `q`, `classification=publication,guidance`, `from`, `to`, `types[]`, `topics[]`, `sort` (`date`, `relevance`,
`title`) and `start`. There is no `robots.txt` (404). Requests are 1.5 seconds apart.

- Every field must be sent, blank ones included. A types-only address returns featured documents instead.
- Type and topic IDs are read from the form. "Standards" and "Model standards" each appear under two IDs; both are sent.
- The site matches any word unless words are joined with AND. The skill joins them unless `--any` is given.
- It splits "2026-0318" into two words unless quoted. The skill quotes such terms.
- It cannot search for apostrophes, so "executive's" is sent as "executive".
- A page holds 25 documents and says "1 - 25 of 3207". The skill checks that the count matches what is on the page, that
  every document has the type or topic asked for, and that dates fall in range.
- Tags mix types and topics. They are told apart by the form's own lists.

## Checked on 30 December 2026

- 207 documents from across the whole list read with none skipped. The last 34 or so have no date, and a few (OIA 2024-0150,
  OIA 2025-0218) have no link; they are returned with nulls.
- OIA responses on workforce since 1 October 2026: three, dated 1 December, 2 November and 5 October, as the site shows.
- Cabinet papers: 123, newest 14 December 2026, as the site shows.

## Tests

The HTML fixtures are cut from live pages: menus, count and result blocks.
