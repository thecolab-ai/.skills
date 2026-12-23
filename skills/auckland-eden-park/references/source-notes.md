# Eden Park calendar

- Authentication: none
- Last verified: 2026-12-23

One unauthenticated GET of https://edenpark.co.nz/events/ reads the
`upcoming-events-grid` up to the footer. The WordPress archive's head
advertises a next page. On 23 December 2026 its second page repeated the
same 24 event links in the same order. The grid itself has no paging controls.
Treat coverage as partial. No archive pages or individual listings are fetched.

An unmatched query returns exit 2. A blocked request or rate limit returns
4, other network failures 5. Preserve Retry-After when supplied. Missing
cards, unexpected markup, unrecognised dates or an entirely expired calendar
return 6. The fixture retains two factual listings with images removed.
