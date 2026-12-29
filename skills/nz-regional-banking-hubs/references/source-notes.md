# Source notes

- Primary owner: ASB Bank Limited
- Primary source: https://www.asb.co.nz/banking-with-asb/regional-banking-hubs.html
- Data licence: ASB Bank Limited, no open licence identified
- Declared outbound hosts: www.asb.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

ASB’s [robots.txt](https://www.asb.co.nz/robots.txt) sets `Disallow: /` for
many automated agents including Python-urllib, httplib, Wget and `*Fetch*`.
Check that your use is permitted before running this lookup.

One public GET for the shared directory. Each location panel supplies a
town heading, address and labelled services. Preserve scheduled times and
the separately stated ATM lobby conditions. Only return a banker day when
the booking service is listed. Ignore contact details. Count location panels and check town uniqueness.
Schedules and location counts can change. Warnings name unverified fields or skipped sites.

No page update or refresh schedule is given. Treat hours as unconfirmed.
Exit 2 for invalid options or unlisted towns, 4 for blocks or throttling,
5 for other network errors and 6 for unverifiable directories or town matches.
