# Source notes

- Primary owner: Coffee Supreme
- Primary source: https://coffeesupreme.com/collections/coffee
- Data licence: No explicit catalogue reuse licence identified
- Declared outbound hosts: coffeesupreme.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET for the NZD Coffee collection. Read embedded product
JSON without running scripts. Compare product links with all product
objects and match each coffee bag variant ID to the page's option text.
Require the Grind and Weight dimensions and a one-time purchase option.
Convert integer cents to a decimal NZD string. Check against each
product price range. Reject new dimensions or paging for review.

The collection had 24 products, including 16 Grind and Weight coffees,
with 285 bag variants. The separate collection feed omitted two items.
Product pages confirmed sample variant prices. Publication dates can
be years old and do not establish price freshness. The fixture trims
the HTML and JSON to the relevant fields with invented product values.
