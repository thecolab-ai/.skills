# Source notes

- Primary owner: Backstreet Bargains
- Primary source: https://www.backstreetbargains.co.nz/products
- Data licence: All rights reserved, terms linked in SKILL.md.
- Declared outbound hosts: www.backstreetbargains.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET per product. Search preserves internal hyphens and apostrophes
after normalising typography. For terms with a simpler spelling, check
page one first even when a later page was requested. Only an empty first
page permits switching spelling. At most two GETs per search.
Check the search heading, page indicators, next link
and count against 30 cards per full page. Use each card’s plain price and unit.
Skip marked-up amounts so struck prices cannot become current prices.
On the product page read the unit and minimum order by the selector.
Use labelled specifications from the long description once per product.
Exclude price-bearing paragraphs, including promotional and former prices.
Check the embedded variant prices against their formatted display values.
Decimal amounts can omit trailing zeros. Accept per metre, item or roll.
Skip unreadable and duplicate records while retaining verified ones.
A non-purchasable optionless parent alongside selectable variants is omitted.
Availability templates contain all possible labels, so use variant flags.

Compare search cards with the actual product and option presentation.
Fixtures retain trimmed markup with synthetic products and prices.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
