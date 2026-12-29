# Source notes

- Primary owner: Nando's Australia
- Primary source: https://www.nandos.com.au/restaurants
- Data licence: Nando’s terms of service section 11, personal non-commercial use only
- Declared outbound hosts: www.nandos.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

[Restaurant sitemap](https://www.nandos.com.au/sitemap.xml) lists URLs under
/restaurants/state/branch. Check all eight jurisdictions are represented.
The single sitemap has no paging or documented refresh cadence. Dates can
change together and do not establish freshness.

Read the branch page's Restaurant JSON-LD only for the requested URL,
including the optional telephone field. Take facility labels only from
ticked rows between the displayed Facilities and Opening Hours headings.
Require address and eight distinct openingHoursSpecification rows. A
Closed pair is explicit. Reject unexpected time formats, special intervals
and partial weeks. No conversion to a UTC offset or recurring calendar.
Checked against the displayed directions and opening hours at Tuart Hill
and Dandenong Plaza on 23 December 2026. The fixture keeps the source
markup and field names with invented values to respect the
[terms](https://www.nandos.com.au/terms-of-service).

A sitemap without verifiable branches exits 6. No match with skipped entries also exits 6.
