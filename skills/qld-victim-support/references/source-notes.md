# Source notes

- Primary owner: Queensland Department of Youth Justice and Victim Support
- Primary source: https://www.data.qld.gov.au/dataset/list-of-victim-support-services
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [catalogue](https://www.data.qld.gov.au/api/3/action/package_show?id=list-of-victim-support-services)
describes the directory as near real time. Individual verification dates
are unavailable. Report the calendar date of the CSV modification stamp
(no explicit zone) as `latest_data`. Flag files over 14 days old.

Read one complete file after checking dataset and resource IDs, licence,
checksum and columns. Accept UTF-8 or Windows-1252. Keep published phone
formatting and split pipe-delimited tags. No provider websites are fetched.
The fixture is a six-row extract of the department's 17 December 2026
file converted to JSON under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
