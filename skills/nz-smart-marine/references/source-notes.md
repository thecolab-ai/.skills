# Source notes

- Primary owner: Smart Marine
- Primary source: https://www.smartmarine.co.nz/
- Data licence: Copyright Smart Marine Boating Fishing Outdoors Limited. All rights reserved.
- Declared outbound hosts: www.smartmarine.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one public /product/{id}/{slug} page. Require the canonical URL,
page SKU and product identifier to match the listing. The Store
Availability panel reads the selected entry in productData.options.
The initial selection prompt is not a variation. The panel omits packages
and warehouse rows. Check lowStock before inStock, as the panel does.
Do not infer a branch label from general product availability. Inventory
refresh schedule unknown.

The fixture uses trimmed selector markup and illustrative listings.

Robots.txt excludes search, /products/details/ and review submission paths. Only canonical /product/ pages are read.
