# Source notes

- Primary owner: Sew It
- Primary source: https://www.sewit.co.nz/
- Data licence: © Sew It. No open licence identified.
- Declared outbound hosts: www.sewit.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for Shopify product suggestions or a product page.
Suggestions can show amounts for enquiry-only machines, so return only
titles and links there. Match the variant selector data to Product offers
by variant ID. Require NZD, matching price and availability, and a
priceValidUntil date on or after today in Pacific/Auckland. The site
labels comparison amounts “Similar Elsewhere”. They are omitted.

The page has no verified revision time. No login, stock quantities or
transaction requests. The fixtures use trimmed structures with sample
names, IDs and dates.
