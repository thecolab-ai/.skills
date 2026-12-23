# Source notes

- Primary owner: Services Australia
- Primary source: https://www.servicesaustralia.gov.au/public-holiday-reporting-and-payment-dates
- Declared outbound hosts: www.servicesaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public HTML page, no pagination. The four accordion tables are grouped under the allowances and pension headings. The lists of covered payments precede the tables. The last column varies between “Next payment date” and “Next Payment”. Dates have a printed weekday which is checked before conversion to ISO format.

Content changes around holidays. No update interval is guaranteed. Page last updated supplies latest_data. Retain the actual period, which may be historical. A missing schedule, changed coverage, uneven table lengths or malformed dates exit 6. Input errors including unmatched dates exit 2, access refusals and rate limits 4, network failures 5.

Services Australia © Commonwealth of Australia, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The fixture trims the linked page to two rows per table and removes unrelated markup. The [copyright notice](https://www.servicesaustralia.gov.au/copyright) excludes the Coat of Arms, logo, protected names and symbols, Commonwealth trade marks, images and identified third-party material. No endorsement implied.
