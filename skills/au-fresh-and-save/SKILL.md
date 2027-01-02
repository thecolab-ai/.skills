---
name: au-fresh-and-save
description: "Look up Fresh & Save Food Warehouse grocery prices in Australia by store and product, alongside its own weekly Coles or ALDI price comparison and matched basket totals. Excludes real-time competitor prices, stock and unit price conversions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld,nsw"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Fresh & Save Food Warehouse"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.freshandsave.com.au/price-comparison/beerwah/"
  thecolab.allowed_domains: "www.freshandsave.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fresh & Save basket comparisons

Read [Fresh & Save Food Warehouse's local comparisons](https://www.freshandsave.com.au/price-comparison/beerwah/).
Use Python 3.10+ with time zone data and the repository's lib/nzfetch.py.
Use the store names returned by stores. Select Coles or ALDI with --vs.
Omit --match for the full displayed basket, or supply a case-insensitive
substring of the product label.

```bash
python3 skills/au-fresh-and-save/scripts/cli.py stores --json
python3 skills/au-fresh-and-save/scripts/cli.py prices Beerwah --vs Coles --match bread --json
python3 skills/au-fresh-and-save/scripts/cli.py prices Armidale --vs aldi --match carrots
```

**Attribute prices to Fresh & Save's comparison.** Its terms on each page
say its prices update daily. Competitor website checks take place on
Wednesday mornings. Comparable substitutes are possible and multi-buys are
excluded. These figures cannot confirm a competitor's current price or stock.

- Show the store, rival, price date (latest_data), UTC retrieval time, URL
  and warning. Dates have no time of day. Amounts are AUD decimal strings.
  Preserve labels. The stated meat and produce basis is 1 kg, but some
  products specify each or an explicit pack size. Avoid inferring unit prices.
- JSON includes results, meta.total displayed lines and meta.returned after
  filtering. Both totals and the store's published basket_saving_aud and
  basket_saving_percent (when shown) apply to all displayed lines. The nominal
  basket has 50 lines. A partial basket has fewer. Items awaiting a check
  or out of stock can be missing. Baskets can differ between rivals.
  Report skipped_count and skipped in the warning. When rows were skipped
  the published totals cannot be fully checked. A miss then exits 6.
  The store directory also warns when expected stores are missing. Its
  total counts only the entries present on the page.
- One page per request, no paging. The store directory is undated. Exit 2
  for bad inputs or no matches in a populated basket, 3 for missing zone data, 4 for blocks, 5 for
  network failure and 6 for unverifiable prices. Comparisons over a week old carry a warning.

[Terms of use](https://www.freshandsave.com.au/terms-of-use/) apply.
Fresh & Save displays a copyright notice. No open licence or commercial
reuse grant was identified. See [source notes](references/source-notes.md).

An empty comparison succeeds when the table is empty, the line count is zero and both basket totals are zero. Prices and stock are unknown.
