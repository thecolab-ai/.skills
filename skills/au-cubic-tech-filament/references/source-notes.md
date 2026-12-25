# Source notes

- Authentication: none
- Last verified: 2026-12-23

[Cubic Technology](https://cubictech.com.au/collections/pla-filament)
publishes a Shopify collection page and a public products.json feed
under each collection path. Each lookup checks the canonical collection,
AU country, active AUD currency and product count on the page before
using prices from the feed. A different market, incomplete product
count or collection requiring another feed page fails verification.
The storefront can show several currencies. No conversion is performed.

Product and variant IDs must be unique in the feed. Check the parent
ID, selected option values, combined option label, positive decimal
price, boolean availability and timestamp. The variant position in the
store can have gaps. Positions reported for skipped items refer to the
response order. The store supplies no separate variant total. Paging
completion refers to products. All 330 variant timestamps matched the retrieval second, so no change date is reported.

A collection count of zero exits 6. The zero is only in the page's data and
nothing on the page says the collection is empty. Exit 2 covers invalid input or no match in a
listed collection, 4 blocked or limited access,
5 network failure and 6 changed or unverifiable data, including a miss
in a partial collection. No account, checkout or cache is used.

The reduced fixture uses selected numeric facts and option labels with
an example product name and simulated unavailable second option.
No descriptions or images are included. See the [terms of use](https://cubictech.com.au/pages/terms-of-use).
