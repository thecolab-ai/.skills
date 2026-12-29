# Source notes

- Primary owner: KitchenAid Australia
- Primary source: https://kitchenaid.com.au/
- Authentication: none
- Last verified: 2026-12-27

The [website terms](https://kitchenaid.com.au/pages/website-terms-of-use)
restrict reuse. Fixtures preserve trimmed field structures with synthetic values.

- `/search/suggest.json` with product type and limit 10 supplies handles.
  No next page or full catalogue total. Ignore suggestion prices.
- Read Product JSON-LD offers from `/products/<handle>` and the matching
  public JSON at `/products/<handle>.js`. Never execute scripts. Reject
  backorder paths excluded by [robots.txt](https://kitchenaid.com.au/robots.txt).
- Join by unique variant URL, verify SKU, AUD amount against integer cents,
  availability and validity. Separate one-based positions for skipped
  feed variants and unpaired page offers. Neither list has a page cursor.
  If every pair fails, return an error. Recheck live as the two requests
  can observe different versions. No published refresh cadence found.
- A variant URL selects the exact verified link locally. The two requests
  still cover the whole product. Only the variant feed supplies the optional
  `compare_at_price` in cents. Show it as AUD when higher than the verified
  price, otherwise return null.
