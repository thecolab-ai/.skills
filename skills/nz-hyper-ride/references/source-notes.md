# Source notes

- Primary owner: Hyper Ride
- Primary source: https://www.hyperride.co.nz/
- Data licence: Copyright Hyper Ride Limited. All rights reserved.
- Declared outbound hosts: www.hyperride.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one public /product/{id}/{slug} page. Match the canonical URL
and product ID and verify the NZD display template. The option selector
uses productData.options. Each row supplies the stockStatusText and
current price. The template shows n2DSProductCode as SKU. The option
URL binding appends the option ID to the product URL. Match this against
the canonical options, since the initial selection can differ. The template crosses out salePrice when specialPrice
is positive and lower than listPrice. Ignore unrelated prices, payment
plans and promotions. The stock refresh schedule is unknown.

The fixture uses trimmed selector markup with illustrative options.

Hyper Ride’s robots.txt excludes /search but allows product pages.
