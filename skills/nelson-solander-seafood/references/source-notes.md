# Source notes

- Primary owner: Solander Gourmet Seafood
- Primary source: https://www.gourmetseafood.co.nz/fresh-fish
- Data licence: No open licence identified. https://www.gourmetseafood.co.nz/
- Declared outbound hosts: www.gourmetseafood.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read a category grid with the All selector (`?product_list_limit=all`).
The `fresh-this-week` command reads the separate
[weekly fresh selection](https://www.gourmetseafood.co.nz/fresh-fish/fresh-fish-available-today).
Its URL says “today” but the page heading says “this week”.
The default weekly specials page omitted two of 26 listings during verification.
Compare the toolbar count to the grid on every call. Match the displayed final,
regular and minimum amounts with the price attributes within each card.
An out-of-stock item can still have a displayed price. Products without an
explicit status remain unknown. No update schedule is given.

The [delivery page](https://www.gourmetseafood.co.nz/delivery-packaging)
describes the Nelson and Richmond local van service. The skill uses online
prices only. No forms, linked product pages or delivery options are requested.
The fixture uses the public HTML structure with invented items and amounts.

The store requests at least three seconds between calls in robots.txt.

If a filter finds no match and any records were skipped, the command exits 6.
A verified empty listing exits 0. No products listed. Stock and prices unknown.
