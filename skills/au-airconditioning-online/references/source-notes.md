# Source notes

- Primary owner: Airconditioning Online
- Primary source: https://www.airconditioning-online.com.au/
- Data licence: © Airconditioning Online. See terms section 12.
- Declared outbound hosts: www.airconditioning-online.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public product search GET. Parse visible price containers separately
for each card, excluding struck prices, screen reader duplicates and
the savings panel. A product redirect uses the main title, price and
summary. Take the middle kW value from an explicit Min / Rated / Max
capacity row only when the table header names a model in the title.
Related product cards are excluded.
latest_data is article:modified_time on the product page when available.
No refresh schedule found. The reduced fixture retains only factual model,
price and capacity fields and links with simplified markup.
See [terms sections 4 and 12](https://www.airconditioning-online.com.au/terms/).

Robots.txt excludes named crawlers including GPTBot and ClaudeBot from this path.

A confirmed empty search succeeds with a note about coverage. Missing or conflicting results exit 6.
