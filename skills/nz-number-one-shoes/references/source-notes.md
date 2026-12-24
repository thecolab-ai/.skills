# Source notes

- Primary owner: Number One Shoes & Hannahs
- Primary source: https://www.numberoneshoesandhannahs.co.nz/
- Data licence: No open licence identified.
- Declared outbound hosts: www.numberoneshoesandhannahs.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one `/search?q=...&p=...` page. Decode only the JSON search data
inside the category object. Check the echoed query, NZ locale, page,
page size and totals. No-match pages offer unrelated popular items.
The store can redirect a brand to its catalogue or an out-of-range
page to page one.

Read unitprice across all listed size variants of a colour, including
numeric and string prices. Only return a common NZD price and named
promotion. Omit stock and internal fields. A generic sale flag also
appears on regular prices. The optional promotion finish has no stated
time zone. No publication date or update schedule is given. The fixture
trims the search object with illustrative values.

The store’s robots.txt disallows automated access to this path. Check permission before use.
