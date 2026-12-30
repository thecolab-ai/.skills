# Source notes

- Primary owner: New Zealand Automobile Association
- Primary source: https://www.aa.co.nz/cars/maintenance/wof/
- Data licence: AA website terms, personal non-commercial use
- Declared outbound hosts: www.aa.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the price table, the scope paragraph, the premium footnote
and two qualifications. The visible failed-inspection FAQ supplies both
recheck conditions and the subsequent fee rule when available. No effective
date or update cadence published.
The page also groups linked locations under drive-in and booking headings.
Only parse those sections for location queries. Never follow the links.
No paging or caching. A missing section or extra fee row fails closed. An
unverified link is omitted with a warning while the branch is retained.
Malformed individual fee or location entries are counted and identified
separately from structural changes. Blocked requests and outages give network errors.

See the [website terms](https://www.aa.co.nz/site-info/terms-and-conditions/website/).
The fixture preserves trimmed structural markers with invented fees,
conditions and branches. It contains no live prices or branch records.
