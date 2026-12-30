# Source notes

- Primary owner: Sexual Wellbeing Aotearoa Trust
- Primary source: https://sexualwellbeing.org.nz/find-a-clinic/
- Data licence: Personal use only. Other uses require written permission.
- Declared outbound hosts: sexualwellbeing.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

GET the public Find a clinic page. Its desktop navigation has distinct
North and South Island clinic links as well as region headings. Check
the number of clinic links against the published count. Name and
skip individual links with missing labels or invalid paths.
No paging. For a single clinic, fetch only its directory URL, checking
both canonical URL and heading before reading addresses, banners and
hours. The Wellington Central page uses Wellington in its heading.
The directory also carries site alerts. Extract published accessibility
paragraphs from the dedicated clinic panel only. Missing information
remains unknown. Unreadable panels are flagged separately from hours.

Updates have no stated cadence. Dates can lack a year. No current
opening status is derived. The clinic page provides summary links for
notices, and the notice body can contain further closures. Do not treat
an absent holiday table as confirmation of regular hours.

Invalid names and unmatched names in a fully readable, populated directory exit 2, access refusals and rate limits 4,
other network failures 5 and unreliable page structures 6. A broken
alert can hide a closure, so reject an unreadable banner. Individual
bad time entries are named and skipped.

The fixtures use trimmed markup patterns with fictitious sites, alerts,
addresses and hours. No clinic records are bundled. Personal use only.
See https://sexualwellbeing.org.nz/terms-and-conditions/ for permissions.

A verified empty directory or holiday hours section succeeds. Blank regular hours are unverified: any holiday hours are kept and marked partial, otherwise the command exits 6. Report which section lists no hours. Availability remains unknown.
