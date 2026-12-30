# Source notes

- Primary owner: NSW Department of Planning, Housing and Infrastructure
- Primary source: https://www.planningportal.nsw.gov.au/major-projects/projects
- Data licence: NSW Crown Copyright – Department of Planning and Environment. CC BY 3.0 Australia for NSW Crown content unless stated otherwise.
- Declared outbound hosts: www.planningportal.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public projects index uses status=Exhibition and zero-based pages of
nine cards. Check selected filter, current page, advertised count, next
link, stage and unique case numbers. Fetch only the requested detail pages.
Verify the canonical URL, heading, stage and application number against each
listing. Allow typography differences in the heading while retaining exact
case numbers and canonical links. Take location from the card pin and
development type and main project number from Project Details only.
Ignore related project panels. Compare the displayed dates to UTC
time elements converted to Australia/Sydney. Skip a project if its dates
exclude today or its fields cannot be verified. Report it as a gap alongside
any verified cases. Treat individual missing detail pages (HTTP 404 or 410)
the same way unless the server asks us to wait. A malformed listing,
duplicate case number, changed total or other network error fails the request.

Exit 2 indicates bad input or an offset outside the listing, 4 blocked or
rate limited, 5 network failure and 6 incomplete or unverifiable data. The
fixture trims the Bombo Quarry entry to one listing and its date fields,
adjusting the count. NSW Crown Copyright – Department of Planning and
Environment, CC BY 3.0 Australia.

Planning Portal robots.txt excludes /search/ from crawling. This lookup uses the projects listing and project pages.

The portal’s “No records available” message with a blank grid and the
Exhibition filter selected exits 0 at offset zero. Later offsets exit 2.

Empty fixtures trim public Exhibition searches on 2026-12-26 UTC.
`lga=1&page=0` returned an empty pagination bar. A nonmatching
`lga=zznonexistent` without a page parameter omitted the bar.
Neither response contained a result count. The CLI requests only status and page.
