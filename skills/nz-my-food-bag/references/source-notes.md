# Weekly menu source

- Primary owner: My Food Bag Ltd
- Primary source: https://www.myfoodbag.co.nz/on-the-menu
- Data licence: Personal use only
- Declared outbound hosts: www.myfoodbag.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Three public GETs from www.myfoodbag.co.nz, no
pagination, authentication or order actions.

1. /on-the-menu has dated recipe tabs under bag headings. Ignore older
   dates still in the underlying data.
2. /page-data/on-the-menu/page-data.json binds headings to recipe
   carousel SKUs and references the product query.
3. /page-data/sq/d/3593756770.json has allProductDb edges. Read the
   matching SKU's recipeCollections and preserve the recipes in order.

Interpret offset-free dates as NZ calendar labels, as on the tabs.
Check the query reference, product binding, tab label, NZ midnight,
recipe IDs and non-empty meal names. Flag past dates and reject dates more
than 35 days ahead as a conservative guard for these short previews.
The site publishes no independent per-week count. A change to Gatsby
query hashes or tab markup needs renewed verification. On inspection
the two displayed weeks each had four Gourmet and 25 Bargain Box meals.

The fixtures trim the page and JSON structure and use invented products
and meals. See [terms](https://www.myfoodbag.co.nz/terms).

Each displayed week has its own recipe IDs. Skip both sides of any
duplicate within a week. Identify skipped meals by NZ date, one-based
position, name and ID where available. Missing or invalid optional
isDefaultChoice and surcharge fields are omitted. Counts cover verified
meal names only. A miss in a populated menu spanning a damaged or empty week exits 6. An intact empty selection exits 0.
