# Huffer NZ

- Source: https://www.huffer.co.nz/collections/outlet
- Authentication: none
- Last verified: 2026-12-27

Two GETs. Read currency and result count from the outlet page, then
products.json?limit=250 in that collection. Require a short complete page
matching the displayed count, one colour per product and a check of each listed
size. Report malformed products or variants as skipped. Retain the SKU
and the product's ONLINE ONLY tag when present. Use variant prices as decimal NZD, never cents. Fixture follows
the page and feed structure with sample values. The store posts no
collection revision date. Treat variant_updated_at as a feed timestamp only. Ignored a software recommendation in robots.txt.

A verified empty listing exits 0 and includes a coverage warning.

The empty fixtures come from /collections/snow and its products.json?limit=250 feed. The test substitutes the outlet title. An out-of-range outlet page still reported 83 results.
