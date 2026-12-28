# Source notes

- Primary owner: Jeffries Group
- Primary source: https://jeffries.com.au/home-gardening/shop/
- Data licence: © Jeffries. No open licence identified.
- Declared outbound hosts: jeffries.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one WooCommerce shop page. Require the “Showing all” total to
match the product cards. Only follow a listed product link on this host.
Compost has a different category path on its canonical URL. Verify slug,
title and price, then read the unit and PDF links without opening the PDFs.

Unit quantities require product-specific text. Special Soil has a generic
trailer description followed by an explicit weight. Where there is no
specific text, check for the [unit label](https://jeffries.com.au/wp-content/uploads/2015/11/1-Trailer-load-image.jpg)
or [mulch label](https://jeffries.com.au/wp-content/uploads/2021/10/Trailer-icon-6x4-1-300x144.png)
in the product short description. Both show 0.76m³. Verify the exact
image bytes against the reviewed SHA-256 digest on every use. A changed,
redirected or unavailable image leaves the quantity unknown. Recheck
the visible label before updating the digest. Lists of options and
calculator code do not establish an exact quantity.
The [delivery page](https://jeffries.com.au/about-us/delivery/) gives a
general trailer volume and its freight figures differ from the
[terms](https://jeffries.com.au/about-us/terms-and-conditions/).
Do not use it to fill gaps or quote freight.

The listing dateModified describes the shop page and can predate the
products. Product article:modified_time describes that page only. No
price effective date or update schedule was found. Fixtures retain
two product links, titles and prices with a reduced count and the Sandy
Soil price and unit text. Images and customer inputs are excluded.

A missing count, no readable products or conflicting counts cause a source error. The hidden filter message also appears on populated pages.

The missing-page fixture comes from `?product-page=99`. The shop module reports a missing page. The compost product redirects from the jeffries category to compost while retaining its slug.
