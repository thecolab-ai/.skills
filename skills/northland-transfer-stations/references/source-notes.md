# Source notes

[Northland Waste](https://northlandwaste.co.nz/help-and-contact/transferstations)
publishes a single directory page with location cards and an embedded
station array. Last verified: 2026-12-27

Authentication: none

Only the station array is decoded. Its links must agree with the visible
directory links. Unmatched cards identify missing map records for the
skip list. Never use a mismatched link for a detail request. Coordinates come from the map, addresses from
`addressLabel`. The detail lookup reads only a directory-listed slug
and checks its heading against the station name. Each request is uncached.
No update cadence or schedule modification date was identified.

A station can have multiple weekly tables. Their preceding labels carry
seasonal dates. Holiday labels and hours can be paired paragraphs in a
single row or one row per holiday. Reject uneven columns and incomplete
weeks. Keep other weekly schedules such as second-hand store hours separate.
Skip unreadable times only after checking day alignment. Read two-column
Price, Pricing, Accepted Recycling and Accepted Rubbish & Recycling tables
in source order, preserving minimums and restrictions. Report unreadable
details and keep unrelated sections as headings only. Hakaru also has a
single-row commercial recycling charge. Its label serves as both category
and item. Preserve cubic metres as m³, including superscripts nested in
inline formatting. Ignore withdrawn times and prices and flag the gaps.
Reject unexpected pagination on the directory or a detail page.
The fixtures retain trimmed page structure with substitute station
data and times. See SKILL.md for terms.

Exit 2 indicates invalid input or no match, 4 blocked or rate limited,
5 network failure and 6 changed or inconsistent data.

A directory without station records cannot be verified and exits 6. A filter miss on a populated list still exits 2. A miss with skipped stations exits 6.
