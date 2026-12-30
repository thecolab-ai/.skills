# Source notes

- Primary owner: New Zealand Companies Office
- Primary source: https://app.companiesoffice.govt.nz/companies/app/ui/pages/individual/search?roleType=DDIR
- Data licence: Crown copyright. CC BY 4.0 unless otherwise stated. Credit MBIE.
- Declared outbound hosts: app.companiesoffice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the full search link in the public banned directors search panel, with
mode=standard and roleType=DDIR. A URL without the mode can give only a form.
For later pages use the register's zero-based start and limit=25. No login,
profile requests or cache. Search terms appear in the URL.

Check the query echoed by indQ, selected role, displayed range, both paging
controls for multi-page results, and one Disqualified record per table row.
The page footer dates the report, not any database revision. Warn for reports
over an hour old and reject times over five minutes ahead of the retrieval clock as a local
freshness precaution. No published refresh interval was found.

The fixture trims the public results table, replacing names and dates and
removing private fields. A blank criterion with a comment occurs on the live
register. Return null and the comment flag. Publication of a record does not
establish who a searcher means. See SKILL.md for usage, terms and failure codes.

Companies Office robots.txt disallows crawling the entire register.
