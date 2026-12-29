# Source notes

- Primary owner: Auckland Art Gallery Toi o Tāmaki, Tātaki Auckland Unlimited
- Primary source: https://www.aucklandartgallery.com/explore/art-and-artists
- Data licence: Copyright Tātaki Auckland Unlimited. See conditions linked in SKILL.md.
- Declared outbound hosts: www.aucklandartgallery.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The gallery renders results for keywords, page, limit=12 and sort_by=relevance.
Check the query, displayed total, current page and card count. Each artwork
link has a number and slug. Verify og:url and read the Artwork information
definition list. Production dates and dimensions are free text. No catalogue
update timestamp or schedule is supplied.

The fixture trims record 5969 and a search card, substitutes artist details
and adjusts the total. Source © Tātaki Auckland Unlimited. Invalid inputs
or pages past the end exit 2, access refusals 4, network failures 5 and unverifiable
responses 6.

A confirmed empty search succeeds (exit 0) with an empty results list. Collection coverage remains unknown.

Keep the exact keyword in the request and verify its echo. The gallery itself handles accent and punctuation variants. Extract artist links only from the attribution. No additional profile requests are made. A malformed card is reported by position and key when available. Missing page structure or no readable cards on a populated page is an error.
