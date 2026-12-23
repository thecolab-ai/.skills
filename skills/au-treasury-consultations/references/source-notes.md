# Source notes

- Primary owner: Australian Government Treasury
- Primary source: https://treasury.gov.au/consultation
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: treasury.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23
The public index shows ten consultations per page. Its first page has no
query string. The second uses `?page=1`. Treasury's open facet can include
closed cards, so the CLI reads the unfiltered list and uses individual card
labels. HTML countdowns and date encoding times are not used as deadlines.

The parser accepts undated cards only when date markup is absent. It checks
visible dates against calendar dates in the time elements,
the item range, next page link, ordering, distinct links and stable total.
An unexpected range, including an out-of-range page, gives exit 6. Changes
between requests can still shift records. The index has no update timestamp.
A first page with no opening in 60 days raises a freshness warning. The
stale-label check compares against the UTC calendar date and allows the
next date in Australia. It cannot determine whether a deadline today has
passed. Use the original consultation for that.
