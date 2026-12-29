# Source notes

- Primary owner: Isaac Theatre Royal
- Primary source: https://isaactheatreroyal.co.nz/whats-on-isaac-theatre-royal
- Data licence: Personal non-commercial browsing only under https://isaactheatreroyal.co.nz/terms-of-use
- Declared outbound hosts: isaactheatreroyal.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET returns the whole programme in the visual cards section. The site's
filters work on that list. Each card has millisecond UTC midnight values for
calendar dates, a separate English date label, venue and category tags and a detail
link. Compare the label against both dates, including weekdays. On verification
one weekday disagreed. No publication cadence or update stamp was evident.
The reduced fixture keeps the card structure and date fields with example titles.

Return the original card category. As local search aliases, treat Family / Kids
and Musical Theatre as matching kids and family shows and musicals respectively.
Preserve literal category searches too. Missing or unreadable tags count as
skips only for category searches. Other queries can still return the card.
Reject redirects before applying any local filters.

Prior written consent is required to modify, copy or distribute content.
Treat a missing section, pagination, an entirely expired list or a network
failure as unknown. Preserve valid cards alongside named skips.
