# Source notes

- Primary owner: Guitar Factory Parramatta
- Primary source: https://guitarfactory.com.au/search
- Data licence: No open licence identified. https://guitarfactory.com.au/policies/terms-of-service
- Declared outbound hosts: guitarfactory.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the public product search with q, type=product and page. Confirm the
echoed term, AUD currency, visible count, page, next link and individual
positions. Broad queries such as fender returned 1,000 results with a last
page at 25. The catalogue refresh interval is unknown.

Use the visible price heading, optional strike-through and stock label.
The discount label is copied from the shop badge with no calculation.
The source URL records the sent query. By default searches normalise
typography and preserve internal apostrophes and model hyphens. The
`--literal` option trims only leading and trailing whitespace.
Discard product link query strings. Reject unrecognised price qualifiers
or labels and repeated links on a page. Report affected positions. A
blocked or unavailable page is an error. The fixture retains trimmed
card markup with synthetic product details and prices.

The shop's robots.txt restricts sorted, combined and multiply filtered collection URLs, while this lookup uses product search.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
