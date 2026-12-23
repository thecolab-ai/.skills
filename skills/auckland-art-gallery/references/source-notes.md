# Gallery source notes

[Auckland Art Gallery Toi o Tāmaki](https://www.aucklandartgallery.com/visit/events)
publishes rendered HTML for its event and exhibition directories.
Last verified: 2026-12-23

Authentication: none

Only the default Upcoming events and Current exhibitions tabs are read.
Featured banners can repeat a listing. Use the grid cards and compare
their unique URLs with the displayed total. Pages contain up to twelve
cards. Fetch subsequent pages with `?page=2` and so on, checking the
selected tab, page number and total each time. Stop with an error on
mismatch or if the section exceeds ten pages.

Dates describe listings, with no stated update cadence. The CLI uses
Auckland's date to flag expired listings and current exhibitions whose
dates have yet to begin. Each card has its page number, and
`meta.source_pages` gives page URLs and retrieval times. No cache.
Fixtures retain trimmed HTML structure with substitute content. See
SKILL.md for copyright terms.

Exit 2 means invalid input or no match, 4 blocked or rate limited, 5
network failure and 6 changed or incomplete listings. No partial pages
are returned on failure.
