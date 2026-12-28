# Public storefront feeds

- Authentication: none
- Last verified: 2026-12-23

All reads go to [Kidstuff Australia](https://www.kidstuff.com.au/). See the website
terms in SKILL.md before using the data. No update schedule is given.

- `/search/suggest.json` with `resources[type]=product` and `resources[limit]=5`
  gives predictive matches under `resources.results.products`. Price ranges are
  decimal strings in the Australian storefront currency. Product availability here can
  include a mix of available and unavailable sizes.
- `/products/{handle}.json` gives the product record with no reliable update date. Check each variant's
  `price_currency` and compare against integer cents from `/products/{handle}.js`.
  Matching by array position can mix up sizes. There is no page parameter for
  these responses. A different product or a list of 250 or more variants fails
  the lookup. Omit individual unmatched or inconsistent variants and report
  their identifiers. At least one variant must pass both checks.
- No site data is cached. These are separate requests, so a change between
  reads can cause a failed cross-check.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.
