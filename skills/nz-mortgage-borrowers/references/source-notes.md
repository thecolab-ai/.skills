# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-borrower-type
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the [C31 workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c31/hc31.xlsx). One download contains the full monthly history, without paging. The fixture retains the headings, release date and two monthly observations. Source and copyright owner © Reserve Bank of New Zealand.

Check Table Description for the publication date and Data for matching amount and loan count series, units, month ends and the repeated investor total. Use either copy of the same investor series if one is missing. Reject conflicting copies or a selection with no usable values. The Bank states a release lag of 18 working days. The parser allows 18–40 calendar days from month end and rejects future releases and warns on releases older than 45 days. These checks are local safeguards. Figures may be revised.

JSON reports total and returned rows for the selected month. Invalid input exits 2, blocked requests 4, network failures 5 and changed workbooks 6.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
