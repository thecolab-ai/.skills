# Source notes

- Primary owner: Coupland’s Bakeries
- Primary source: https://www.couplands.co.nz/our-foods/
- Store information: https://www.couplands.co.nz/online-store/
- Authentication: none
- Last verified: 2026-12-27

One GET reads the range or category path. Only public cards under
Our Foods are included. Bread uses the dropdown labels because it
includes a range absent from the tiles. Match a tile heading to the
dropdown using its exact category URL. Retain the dropdown label even
when a tile has no matching heading. The catalogue has no stated
refresh interval or price date. The landing page's WordPress modification
date describes the page template, not product updates.

Read only show-price panels. Ignore amounts in hide-price panels.
Report labels for shipping, collection and in-store lines as written.
The storefront's stock flags do not distinguish these options. Ambiguous
amounts, including multi-price promotions, are skipped and disclosed.
The separate weekly specials page and purchase links are outside scope.

The site's footer reserves all rights. Fixtures use trimmed markup with
invented names, prices and links. Run `python3 scripts/test_contract.py`
offline, or `python3 scripts/smoke_test.py` for fixtures and a live range.
