# Source notes

- Primary owner: Shoe Clinic Franchises Limited
- Primary source: https://www.shoeclinic.co.nz/
- Data licence: Personal non-commercial use or research with acknowledgement. See SKILL.md.
- Declared outbound hosts: www.shoeclinic.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One predictive search request to /search/suggest.json supplies dollar
ranges in the NZ storefront. For one product, join /products/{handle}.json
(NZD, SKU and update timestamps) with /products/{handle}.js (integer cents,
size selector, width tag and online availability) by product and variant
IDs. Require prices, labels and size coverage to agree before filtering.
Reject duplicate or potentially capped variant sets. SKU need not be unique.
The publisher's update times do not establish when stock changed.

Check against the product heading, width text, selected size, currency and
sold-out option labels. The trimmed fixture uses invented products and
reorders the variants to exercise matching.
