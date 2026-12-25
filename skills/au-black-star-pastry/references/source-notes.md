# Source notes

- Primary owner: Black Star Pastry
- Primary source: https://blackstarpastry.com/collections/cakes
- Data licence: No open licence identified. [Website terms](https://blackstarpastry.com/policies/terms-of-service).
- Declared outbound hosts: blackstarpastry.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Each lookup reads the Australian collection page and its public Shopify
products.json feed. Confirm the currency, canonical URL and collection
total before accepting the feed. Collection paging is complete when the
product count matches. Only collections fitting one 250-product feed page
are supported. Collections can overlap.

Check each variant against its parent ID and option values. Missing options
are reported separately. Skip positions start at one in the feed. There is
no independent variant count, update schedule or order-slot information.
The fixture uses sample names and identifiers, two portion labels and price
facts with simulated availability. No catalogue descriptions are bundled.

Exit 2 indicates invalid input or no match in a collection with products.
A collection exits 0 with no results only when its page displays "No products found"
and its feed is empty too. A zero count without that notice exits 6. Exit 4 blocked or rate limited, 5 a
network failure, and 6 changed or unverifiable data or no match in a partial collection.

All variant timestamps matched retrieval to the second on the live feed. Treat them as feed metadata only. Missing or invalid timestamps are null.
