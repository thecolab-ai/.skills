# Source notes

- Primary owner: INOVA Air Purifiers Australia
- Primary source: https://inovaairpurifiers.com.au/collections/replacement-filters
- Data licence: © Inova. All rights reserved.
- Declared outbound hosts: inovaairpurifiers.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Follow the eight series links on the [filter collection](https://inovaairpurifiers.com.au/collections/replacement-filters).
Each command fetches the series page and its public products.json with
a 250 product limit. The general collection spans pages and is outside
this lookup. Only single-page series with matching product counts are
supported. Join cards to the feed by handle. Check AUD, title and
price and require one default variant. Availability is its available flag.
The feed’s updated_at moved with each request on every E8 product, so
product update and price effective dates are unknown.

The reduced fixtures retain two E8 product cards with the matching
factual fields from the feed. Images and descriptions are omitted.
