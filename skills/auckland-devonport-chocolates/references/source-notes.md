# Source notes

- Primary owner: Devonport Chocolates
- Primary source: https://www.devonportchocolates.co.nz/collections/all
- Data licence: No general reuse licence found
- Declared outbound hosts: www.devonportchocolates.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the displayed collection first. Follow numbered pages, checking canonical
URLs, next links and the product count across pages. Match each card by handle
and title to the [public collection feed](https://www.devonportchocolates.co.nz/collections/all/products.json?limit=250&page=1).
It includes products absent from the retail pages. Ignore those. Read until
a short batch, with a 20-page safety limit on each source. Check the lowest
option price and availability against the card. Report gaps if either page
changed or an option was unreadable. Feed timestamps can reflect retrieval. Product edit dates are unknown.

[Store terms](https://www.devonportchocolates.co.nz/policies/terms-of-service)
specify NZD and allow price corrections. Fixtures retain trimmed structures
with substitute products, dates and amounts. No cart or customer endpoints.
Invalid arguments exit 2, access refusals 4, network failures 5 and
unverifiable listings 6.

A verified empty listing exits 0. Check the source before relying on availability.
