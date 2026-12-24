# Source notes

- Primary owner: Reserve Bank of Australia
- Primary source: https://www.rba.gov.au/statistics/tables/csv/f4.1-data.csv
- Data licence: RBA Copyright and Disclaimer Notice and APRA copyright (see SKILL.md)
- Declared outbound hosts: www.rba.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use Paid Deposit Rates F4.1 from the monthly statistical tables. F4 contains
advertised rates and has a different scope. The 7 December 2026 publication
contained July 2019 through October 2026. Compared July 2019, September 2026
and October 2026 to the XLSX Data sheet. The fixture keeps the CSV headers
and three dates with synthetic values. Source: RBA 2026 and APRA.

Check the ordered IDs and titles, frequency, basis, units, credit, uniform
publication date and consecutive month ends. Ignore empty padding lines.
Warn after 45 days from publication in Australia/Sydney. Allow 60 days between the last month end and publication. Future publications
fail. JSON errors have empty results. Exit 2 means invalid sector or month,
3 missing zone data, 4 refusal or rate limiting, 5 network failure and 6
unverifiable data.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
