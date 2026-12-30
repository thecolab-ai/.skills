# Knit World NZ

- Source: https://knitting.co.nz/collections/yarns-new-zealand-made
- Authentication: none
- Last verified: 2026-12-27

Two public GETs. Read currency and total from the collection HTML. Compare
with products.json?limit=50 and check every product's option values against
its variant titles. The feed price is a decimal amount. Shipping weight
is not a yarn length or ball weight. Read explicit size, gram weight,
length, meterage and fibre or blend lines. Older listings start with a
fibre percentage, approximate metres and grams on consecutive lines.
Preserve any hank wording. Report skipped products and variants by name. Trimmed fixtures use sample data.
An unrelated software recommendation in robots.txt was ignored.

The collection with filter.v.price.gte=99999 showed zero products and a no-match message. Page 2 of the feed returned an empty products array. Each alone is insufficient.
