# Source notes

- Primary owner: Queensland Government
- Primary source: https://www.qld.gov.au/community/cost-of-living-support/concessions/energy-concessions/electricity-gas-rebates
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: www.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read one unpaged household rebate page. Check its displayed Last updated
date against DCTERMS.modified. Use that date for latest_data and reject
a future or over 366-day-old update. This is a local freshness guard.
No separate effective period is assumed. The page has a different Last
reviewed date.

Verify both annual rate labels and GST wording and retain the whole
Eligibility section. Total and returned count the two rates. Dollar
values remain decimal strings. The fixture trims navigation, application
instructions and markup from the page updated 10 July 2026.
