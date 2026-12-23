# Search page fields

- Primary source: https://www.harrisfarm.com.au/search
- Authentication: none
- Last verified: 2026-12-23

The public search HTML has a numeric ID to location name map in
`storeMatrix`. Each product in the first list under `product-grid` has
a `data-location-prices` JSON object keyed by those IDs. Read the
requested key without falling back to `data-browse-price`, the generic
product feed or the unmapped ID 1. Check against the same key on the
linked product page. Ignore compare-at prices, which may have other units.

Only `data-available-locations` supplies the availability flag. Some
cards lack that list. Never interpret a missing list as an empty list.
The search title identifies the query, hit count and page after page 1.
Check card count against that total and the observed 50-item page size.
Ignore other lists on the page, including unrelated recommendations.
