# Source notes

- Primary owner: TANK New Zealand
- Primary source: https://www.tankjuice.co.nz/menu
- Terms: https://www.tankjuice.co.nz/terms-of-use
- Authentication: none
- Last verified: 2026-12-27

The smoothie page links to each other category at `/category/{section}`.
Use the listing links and names, then the matching heading on the single
`/product/{slug}` page. The listing's quick view shows NZD but only one
amount and includes generic stock messages. The product page
gives prices by label. Both layouts must agree on prices when present.
Read the menu description only from the paragraph immediately after
the product heading. Omit conflicting descriptions and flag the conflict.
For single-size foods the CLI compares the matching card's quick-view
data, reporting conflicts or missing comparisons without exposing
quick-view amounts. Drinks have multiple sizes and no size match.

Webflow's Last Published comment dates the site build. No price
effective date or update schedule is given. The 90-day warning is a
precaution. The CLI ignores undated banners and unrelated recommendations.

TANK reserves all rights. Fixtures use the live markup structure with
invented products and prices. Run `python3 scripts/test_contract.py`
offline or `python3 scripts/smoke_test.py` for fixtures and one product.
