# Source notes

- Primary owner: Shoe Science
- Primary source: https://www.shoescience.co.nz/
- Data licence: © Shoe Science. No open licence identified.
- Declared outbound hosts: www.shoescience.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one /search page (type=product) or /products/{handle} page. Validate
the echoed query, active page and result positions within pages of 36.
Use the visible title and optional Width and Terrain fields. Discard link
tracking parameters. Search titles and search matches can be broader than
the shoe name.

Use the product JSON embedded on the same page as the size selector.
Cross-check each variant ID, displayed US size, NZD cents and availability
against the selector's option and disabled attribute. Inventory tracking
can be off. The selector indicates an online choice only. The publication
timestamp is for the listing, with no price or inventory revision time.
Fixtures retain page structure with sample names, IDs, prices and sizes.

The empty fixture keeps the main section from `/search?q=zzqxxvvq&type=product&page=1`. Its message repeats the query. Checked 26 December 2026.
