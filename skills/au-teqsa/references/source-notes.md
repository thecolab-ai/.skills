# Source notes

- Primary owner: Tertiary Education Quality and Standards Agency
- Primary source: https://www.teqsa.gov.au/national-register
- Data licence: CC BY 3.0 Australia with exceptions
- Declared outbound hosts: www.teqsa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Provider links from the National Register lead to one public HTML record each.
The canonical link must match the requested provider URL or its exact root-relative path.
Require the Overview and Registration panels. The Overview contact fields supply
`head_office_address` and `website` where present. Missing or unreadable contact
fields are null. Only HTTP(S) website links are returned. The CLI never visits them.
Leave the trading-name string intact because names can contain punctuation.
The register supplies no page update date or guaranteed update schedule.
Quote the registration wording even for old or pending entries.

The fixture trims the Monash College Pty Ltd page to its canonical URL and
two panels, omitting tooltip bodies and whitespace. Credit the Tertiary
Education Quality and Standards Agency under its [copyright terms](https://www.teqsa.gov.au/copyright).

Errors use exit 2 for invalid input, 4 for blocks, 5 for unavailable pages
and 6 for unverifiable structure. No failure establishes registration status.

Robots.txt excludes search paths, but allows the provider pages used here.
