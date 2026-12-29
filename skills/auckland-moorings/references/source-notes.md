# Source notes

- Primary owner: Auckland Transport
- Primary source: https://at.govt.nz/maritime-safety/moorings/moorings-for-sale-or-rent
- Data licence: Auckland Transport copyright, personal non-commercial access. See source terms.
- Declared outbound hosts: at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A single GET fetches the sale and rental location panels. Each table is
one advertisement. Blank field labels cannot establish licence terms.
Missing or unlabelled licence information and absent dates remain unknown.
The fixture uses trimmed table markup and selected public facts, without
seller details or free-form ad copy. See SKILL.md for AT terms.

`empty.html` keeps five explicit no-listing panels from the 26 December
2026 GET. The page also listed 83 ads. Beach Haven said “No listings”
and the longer messages named the area, sometimes using a shorter name.
An empty panel without a message cannot establish absence.

The parser rejects missing tables without explicit no-listing text, mixed
panel IDs and incomplete tables. It skips malformed ads and all copies of
duplicate numbers. A search with only unverifiable matches fails. Chart
datum values can be blank, unitless or descriptive. Keep the published
text when present. Warn on pages over 31 days old.
That last limit is a local freshness check on the page, independent of ad age.
Explicitly empty areas succeed. Invalid input or other misses in a populated list exit 2, access blocks 4, network failures 5 and changed
markup 6.
