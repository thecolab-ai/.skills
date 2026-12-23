# Source notes

- Primary owner: Sendle
- Primary source: https://www.sendle.com/domestic
- International source: https://www.sendle.com/international-delivery
- Data licence: Sendle copyright, all rights reserved
- Declared outbound hosts: www.sendle.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read table cells and adjacent conditions from a single GET. Strip HTML
comments and reject explicit hidden or struck content in a required
table. External stylesheets and post-load changes are not evaluated.
For prices, require the GST switch and successful Sydney Standard Tier 4
cache state in the original HTML. Read dataUpdatedAt without evaluating
script. Reject caches older than 24 hours or more than five minutes
ahead of UTC. These local checks date the query, not the underlying prices.
Ignore promotional comparison cards.

Sendle’s page reads the cached rows even when needsRefresh is true
(`!0` in the page script). The browser then requests a refresh. Return
the original table with a warning in that case. Never trigger the refresh.
Require a recognised flag, no error and a non-invalidated successful query.

The fixture trims table markup and cache structure, replacing price,
duration and size examples with invented values.
