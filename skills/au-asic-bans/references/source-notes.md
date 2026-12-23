# Source notes

- Primary owner: Australian Securities and Investments Commission
- Primary source: https://data.gov.au/data/api/3/action/package_show?id=asic-banned-disqualified-org
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the [organisations](https://data.gov.au/data/dataset/asic-banned-disqualified-org) and [persons](https://data.gov.au/data/dataset/asic-banned-disqualified-per) packages published weekly by ASIC under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/). The organisations file covers credit and financial services entries. The persons file also includes disqualified directors and other record types. Coverage is limited to the public extracts.

Take the source date from the CSV resource description. Reject extracts older than 10 calendar days or over one day ahead of UTC. Verify the download size and header before matching locally. The organisation CSV uses tabs while the persons CSV uses commas. Preserve document numbers including their leading #. Some repeat. The December 2026 persons extract includes a reversed date range. Show both dates with a warning.

The fixture uses trimmed organisation rows, actual headers and metadata with adjusted byte counts. Person records are synthetic. The CLI does not follow register links in data rows or infer identity from addresses.
