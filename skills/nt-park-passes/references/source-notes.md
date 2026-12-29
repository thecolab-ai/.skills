# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/parks/visitor-pass
- Data licence: Northern Territory copyright, limited fair dealing
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads both tables. Validate duration order, fee group labels,
currency format, unique rows, region values, conditions and the agreement
between any visible update date and dcterms.modified. The current page
hides its update paragraph in an HTML comment. Use the metadata date and
ignore commented content. Warn on revisions more than a year old and reject future dates. No independent park count or fee effective date is published.
The page held 47 listings and five durations on verification. Exclusion
searches count the two parks in the separate-pass paragraph independently.
Only return such a match when the page explicitly names both parks and
specifies a separate pass.

Fixture retains the table structure with shortened sample rules,
invented places and example prices. See [NT copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy).

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
