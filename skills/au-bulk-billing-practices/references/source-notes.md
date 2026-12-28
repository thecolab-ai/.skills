# Source notes

- Primary owner: Department of Health, Disability and Ageing
- Primary source: https://www.health.gov.au/bulk-billing
- Data licence: No separate open licence found. See SKILL.md for restrictions.
- Declared outbound hosts: www.health.gov.au, healthgovau.github.io
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The department's map reads gp-bb-finder.json with a daily cache parameter. The download has no data timestamp. On verification the file had 3,362 rows across eight jurisdictions. 23 omitted the name field. Keep duplicates and derive postcode only from the terminal state and four digits in the address. Reject a directory below 3,000 rows, missing states or missing name column. These checks cannot detect every omission.

Checked listings against the map feed for 3340, 4127 and 2648. Keep optional phone strings with leading zeroes and map the source url to website. Omit placeholders, malformed links and non-web schemes. The CLI never requests these links. Redirects, missing jurisdictions and a changed file shape fail verification. Individual invalid features are identified by position and name or address. Fixture preserves the trimmed source structure with invented values to avoid bundling restricted content.

The Health Department’s robots.txt leaves the public directory page open to general crawlers.
