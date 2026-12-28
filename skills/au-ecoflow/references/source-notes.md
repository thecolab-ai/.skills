# Source notes

- Primary owner: EcoFlow Australia
- Primary source: https://au.ecoflow.com/collections/portable-power-stations/products.json
- Data licence: © EcoFlow AU. All rights reserved.
- Declared outbound hosts: au.ecoflow.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Request 50 products per page until an empty products array, within 20
requests. Repeated pages fail. The feed has no independent total. Check
unique product and variant IDs and the variant parent. Count all variants
before local filtering. total counts returned matches. Skipped entries
identify product or option positions starting at one. Paging completion
does not guarantee that all entries were readable.

The AU storefront displays A$ prices. Product page structured offers
identify AUD. Collection prices are decimal dollar strings. The variant updated_at may reflect page load time. Keep its
offset, reject timestamps over five minutes ahead and
flag updates older than 24 hours as a local precaution. No guaranteed
refresh interval. Site terms linked in SKILL.md. The fixture retains
the feed field layout with synthetic values. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a full live listing.

A verified empty collection exits 0 with `results: []`. Unreadable data still exits 6.
