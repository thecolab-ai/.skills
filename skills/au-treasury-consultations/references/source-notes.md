# Source notes

- Primary owner: Australian Government Treasury
- Primary source: https://treasury.gov.au/consultation
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: treasury.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public index shows ten consultations per page. Its first page has no
query string. The second uses `?page=1`. Treasury's open facet can include
closed cards, so the CLI reads the unfiltered list and uses individual card
labels. HTML countdowns and date encoding times are not used as deadlines.

Treasury uses both /consultation/ and /consultations/ paths, nested
consultation links and /review/ pages. Keep encoded slugs as published.
The parser accepts undated cards only when date markup is absent. A single
date must stand alone in its field. The parser checks
visible dates against calendar dates in the time elements,
the item range, next page link, ordering, distinct links and stable total.
Unreadable cards and all occurrences of repeated links on a page are
reported by their one-based positions. Overlapping verified URLs across
pages fail the search because page boundaries may have shifted.
A wholly unreadable page or unexpected result range gives exit 6. Changes
between requests can still shift records. The index has no update timestamp.
A first page with no opening in 60 days raises a freshness warning. The
stale-label check compares against the UTC calendar date and allows the
next date in Australia. It cannot determine whether a deadline today has
passed. Use the original consultation for that.

Treasury robots.txt blocks named agents including GPTBot and ClaudeBot sitewide and restricts /search for general crawlers, while the CLI reads /consultation.

A page without readable cards exits 6. A filter miss on fully readable pages exits 0 with a coverage warning. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.

On 26 December 2026 the public index linked to page one as `?page=0`.
The `out-of-range.html` fixture trims `?page=999`. Its empty message
appeared alongside a nonzero result count and cannot establish an empty index.
