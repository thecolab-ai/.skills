# Source notes

- Primary owner: Wools of New Zealand
- Primary source: https://woolsnz.com/growers
- Data licence: No open licence found on the growers page
- Declared outbound hosts: woolsnz.com, docs.google.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The growers page's market widget reads a public Google Sheets publication called Wool Sale Data. The CLI reads the HTML for Sale (gid 0), Prices (1) and Season (2) from the publication linked in `meta.workbook`. It never uses the widget's fallback snapshot. Each tab is a single table. The chart and sale header must agree on both sale dates and codes and on the latest SWI. At a season rollover, fewer than two comparable sales will fail this check. The 42-day limit accommodates breaks between auctions and cannot detect a missed individual sale.

Prices has 25 rows in six sections and no sale code. The CLI checks column labels, section counts, unique grades and numeric changes when supplied. Separate tabs may update at different times. The text output lists section, micron range, type, grade or length, current price and previous price in order.

Fixtures retain a few cells from the 17 December 2026 publication, removing notes, prose, formatting and unused rows and renumbering rows. The offline test adjusts section counts for that extract. The live smoke test checks the full layout.
