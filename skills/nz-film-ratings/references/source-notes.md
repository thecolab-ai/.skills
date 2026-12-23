# Find a rating

GET [the public search](https://www.classificationoffice.govt.nz/find-a-rating/?search=Shrek&page=2)
with `search` and a one-based `page`. No login or API key. The numbered
results follow optional featured cards. Read only the listing section.
The total, 20-record page size and Load more or final-record marker must
agree. The site gives no snapshot ID, so results can change between calls.

The fixture trims the single GTA listing to its factual fields and structural
markers. The Office publishes some records without a rating symbol, including
an Exempt note. Preserve those notes separately from the symbol.

- Authentication: none
- Last verified: 2026-12-23
