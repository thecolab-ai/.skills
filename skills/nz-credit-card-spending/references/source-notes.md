# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-spending
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Each request reads one full unpaged workbook for cards
[used](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c13/hc13-used-in-nz.xlsx)
or [issued](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c13/hc13-issued-in-nz.xlsx)
in New Zealand. Check the title, publisher, units, series IDs and month-end
sequence from the first month. Totals count the rows for the selected
month. Missing or invalid observations are listed by cell. Reject an
entirely unreadable month. Source and copyright owner © Reserve Bank of New Zealand.
Fixtures retain headings, release date and three observations per workbook.

The Bank states a 15 working day lag. Allow 15 to 38 calendar days after
month end and reject releases in the future and warn when older than 45 days.
Invalid inputs exit 2, access refusals 4, network failures 5 and changed
workbooks 6.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
