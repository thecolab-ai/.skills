# Public storefront feeds

- Authentication: none
- Last verified: 2026-12-23

All reads go to [Kathmandu Australia](https://www.kathmandu.com.au/). See the website
terms in SKILL.md before using the data. No update schedule is given.

- `/search/suggest.json` with `resources[type]=product` and `resources[limit]=5`
  gives predictive matches under `resources.results.products`. Price ranges are
  decimal strings in Australian dollars. The broad availability flag can
  include store-only sizes and is omitted.
- `/products/{handle}.json` gives the dated product and variant records.
  Compare each SKU, AUD amount and variant URL with the product page's
  JSON-LD offers. A ProductGroup can cover several colours. Only the exact
  requested handle counts. Report the Schema.org availability label as given.
  There is no paging. Reject mismatches and possibly truncated lists (250+).
- `meta.latest_data` is the product record's update time. The offer itself has no
  stock timestamp. The two requests can disagree if prices change between reads.
