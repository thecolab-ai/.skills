# Source notes

- Primary owner: Getaway Motorhome Sales
- Primary source: https://www.getawaymotorhomesales.co.nz/catalog
- Data licence: © Travvia. All rights reserved.
- Declared outbound hosts: www.getawaymotorhomesales.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET reads the server-rendered catalogue. Check the JSON-LD
ItemList positions against the visible cards. Match vehicle links, stock
numbers, make, model, title, year, NZD price and odometer in kilometres.
Use sleeping capacity from the visible berth label and tooltip. The
structured seating field describes a different measure.

At verification the site included coming-soon titles on vehicles also
marked InStock in the structured offers. Omit that availability field.
Return the visible stock number after checking the structured SKU.
Read the optional previous price from the separate span preceding the
current price. Ignore financing, descriptions and enquiry forms. The
catalogue has no stated refresh schedule. [robots.txt](https://www.getawaymotorhomesales.co.nz/robots.txt)
allows public paths and excludes administration. The fixtures trim public
markup and offer fields with illustrative vehicle details.

An empty ItemList alone cannot verify stock and exits 6. A filtered miss in a populated catalogue exits 2, or 6 if any card was unreadable.
