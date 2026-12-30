# Source notes

- Primary owner: Akaroa Salmon
- Primary source: https://akaroasalmon.co.nz/products.json
- Data licence: Private noncommercial use only
- Declared outbound hosts: akaroasalmon.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[Terms of service](https://akaroasalmon.co.nz/policies/terms-of-service)
restrict use to private, noncommercial purposes and describe backorders.
Fixtures preserve the field structure with substitute products and values.

Read products.json?limit=250&page=1 and compare all product links and the
total to [All Products](https://akaroasalmon.co.nz/collections/all).
Reject a full API page, paginated shop, count or known link differences,
unverified NZD currency or missing announcement. Skip malformed products
or options by name. An inconclusive miss on partial data exits 6. Match
displayed sizes only. The feed's grams field can differ from pack labels. Treat each online
flag as the catalogue value alone. The visible starting price can refer to
a sold-out size. Check option labels against each product's variant selector.

No update schedule is given. The storefront can regenerate timestamps on request. Product and price update dates are unknown. Notices may have no year. No freshness inferred.
