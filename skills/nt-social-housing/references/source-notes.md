# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/property/social-housing/apply-for-housing/apply-for-public-housing/waiting-list
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The waiting-list page publishes estimates and application counts in the first
two visible tables. Strip HTML comments because they can contain older figures.
Validate table titles, both header rows, bedroom order, all six named regions,
coverage statements, matching snapshot dates and application totals along both
axes. A damaged regional row is skipped. Omit unverified application
totals and reject a disagreement between complete rows and column totals.
Other tables on the page have different populations or reporting periods.
The publisher supplies no guaranteed update schedule here. Preserve historical
dates independently of the fetch date. No pagination or cache is used.

The fixture uses the observed structure with invented counts and bands under
the [government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy).

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
