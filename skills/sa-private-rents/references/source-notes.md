# Source notes

- Primary owner: South Australian Housing Trust
- Primary source: https://data.sa.gov.au/data/dataset/private-rent-report
- Data licence: CC BY 4.0
- Declared outbound hosts: data.sa.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the DATA SA CKAN package_show response for private-rent-report.
Check resource count and take the greatest named quarter, independent of
order. The sole download is its XLSX. Check the URL and size against the
catalogue and validate the printed period, weekly units, notes, all column
headings, both geographic sections and closing totals. No paging.
Use the Suburb or PC sheet only. Exclude region and SLA sheets.

The source is Consumer and Business Services rental bond data provided by
the South Australian Housing Trust. Latest data means quarter end in
Australia/Adelaide. Publication can lag. After 135 days flag stale and
after 365 days fail. These are local safeguards. At verification the newest
quarter ended 30 June 2026 and was already stale.

The JSON fixture is a trimmed transcription of PC rows 8–10, 14–18, 105,
135–137 and 273–274 with catalogue fields. Tests rebuild the necessary
workbook parts. Adapted from South Australian Housing Trust via DATA SA,
https://creativecommons.org/licenses/by/4.0/ .

Errors cover invalid or absent locality (2), missing timezone (3), blocked
or rate limited (4), network failure (5) and unverifiable releases (6).
