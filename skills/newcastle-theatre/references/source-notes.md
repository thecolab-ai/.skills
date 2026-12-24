# Civic Theatre Newcastle

- Primary source: https://civictheatrenewcastle.com.au/whats-on
- Authentication: none
- Last verified: 2026-12-23

The public “load more” links expand the same server-rendered listing in batches of 12. On verification the first three views held 12, 24 and 36 cards. Both page 5 and the [expanded view](https://civictheatrenewcastle.com.au/whats-on?page=9) contained 66 unique shows and no next link. The CLI uses the expanded view in one request. Cached views can differ. The CLI never joins views or follows ticket links.

An empty listing has no card grid and shows a notice such as “No shows match your filters.” (checked with a venue and date filter that had no shows). Only that visible notice, on a finished page with no next link or loading problem, exits 0. A filter that matches nothing in a listed calendar exits 2.

Reject a remaining pager, a single batch or less, 120 or more cards, repeated links, changed card counts or fields, or unrecognised dates. Warn if the calendar includes past shows in Sydney local time. No independent total or publication date is available. Tests use the trimmed card structure with fictional data, including a sold-out flag. No artwork or event descriptions are bundled.
