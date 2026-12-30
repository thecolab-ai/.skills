# Source notes

- Primary owner: Southern Woods Tree Nursery
- Primary source: https://www.southernwoods.co.nz/buy-plants-online/
- Data licence: No open licence identified. https://www.southernwoods.co.nz/terms-and-conditions/
- Declared outbound hosts: www.southernwoods.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one public WooCommerce search page per request. Use the result
count and numbered links to check pagination. The accessible page label
can be one higher than the printed page number after an ellipsis. Verify
the displayed number against the link destination instead. When a result
range is shown, check that its offset and the page count agree with a
fixed page size and a potentially shorter final page. The reduced fixture
shortens the search and adjusts its total. Search results alone do
not establish stock, grade or pricing.

Read common names from each card or the heading immediately after the plant
title. Growth rate and height estimates come from the labelled growth list.

On a product page match the embedded variation data by pot-size key
to the labelled grade and size. Compare the current visible price with
display_price, ignoring struck-through amounts. Keep bulk price conditions
and the availability message with the same variation. Some backorders have
no stock count. The page can also explicitly state a variety is no longer
grown. Never use a zero catalogue price as a retail offer.

Article modification dates are available but the inventory refresh
cadence is unknown. No checkout links, order controls or trade logins
are used. Section 2 of the terms distinguishes retail and trade pricing.

On 2026-12-26 the search for `zzqpinezzq` returned the filter tally and
empty widget in `empty.html`. The apple search also had the widget on both
populated pages. Require the no-products tally to confirm an empty search.
