# Source notes

- Primary owner: Ministry for Cities, Environment, Regions and Transport
- Primary source: https://mot-analytics.gitlab.io/safety/fatals-reporting/HTML_publish_website.html
- Data licence: See Ministry copyright policy. No separate licence verified for embedded reports.
- Declared outbound hosts: mot-analytics.gitlab.io
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The Ministry embeds [the daily report](https://mot-analytics.gitlab.io/safety/fatals-reporting/HTML_publish_website.html) on its [road deaths page](https://www.transport.govt.nz/statistics-and-insights/safety-road-deaths) and [the holiday report](https://mot-analytics.gitlab.io/dev-sijin/annual_provisional_fatals/Holidays.html) on the [holiday tab](https://www.transport.govt.nz/statistics-and-insights/safety-road-deaths/holiday-periods/inner). One GET per command. The surrounding site challenged one network but the reports were accessible directly.

Use only the Deaths year-to-date widget for the requested grouping. Its embedded JSON contains all columns before display pagination. Check header years, update date, cutoff and row lengths. Reconcile each complete count column against the national Total before filtering. A column with invalid counts can only be checked for a subtotal no greater than the published total. Flag skipped rows and report readable subtotals. Exclude calendar-year, fatal crash and record-level widgets. The holiday page has separate national summary tables with an SVG trend column. Preserve date labels and the red live count marker. Match detail tables by tab heading and column name. Reconcile each shared period with the national summary before selecting a region. Include readable counts from skipped rows in this check whenever the columns align. Only a period with missing counts can have a lower subtotal. A detail table may omit a national zero year. Leave that period absent. Apply the summary live marker to the same period in its detail rows.

The report host refused robots.txt (HTTP 403), so crawler rules are unknown. Both reports are updated daily. As a local freshness guard, warn on updates older than 36 hours and reject updates over five minutes ahead. Assume New Zealand local time because no offset is printed. The reports can update independently. [Ministry copyright policy](https://www.transport.govt.nz/footer/disclaimer) covers Crown material on the Ministry site. Fixtures use reduced published markup and substituted counts.
