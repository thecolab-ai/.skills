# Source notes

- Primary owner: Alternative Brewing
- Primary source: https://alternativebrewing.com.au/
- Data licence: No open licence identified
- Declared outbound hosts: alternativebrewing.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The [store policy](https://alternativebrewing.com.au/policies/terms-of-service)
discusses privacy and payments. No rights to republish assumed. Tests use
synthetic data in the observed field layout.

- Anonymous GET to `/search/suggest.json` for ten product suggestions.
  No next page. Ignore search prices and links outside the product path.
- Request `/products/<handle>?currency=AUD` and the public product JSON
  at `/products/<handle>.json?currency=AUD`. Regional defaults can be
  euros. Verify the canonical URL, active currency and both currency
  fields. Never convert amounts. The feed gives decimal strings. The
  page can use commas for thousands.
- Pair every feed variant with a unique Product JSON-LD offer by ID.
  Check product ID, label, SKU and price. Report the offer's availability
  only as a structured flag. Recheck live because the two sources can
  change between requests. No fixed refresh interval found.
- Positions are one-based in their respective lists. No pagination
  within a product. Withhold conflicting pairs. If no pair verifies,
  return an error. Read JSON as data without running storefront scripts.

The variant updated_at can coincide with retrieval to the second, so it cannot establish a product update time.
