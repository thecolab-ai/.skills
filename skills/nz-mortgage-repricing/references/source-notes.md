# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-fully-secured-by-residential-mortgage
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the unpaged [S33 detailed workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s33/hs33.xlsx).
For December 2004 to November 2016 use the [long-run workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s33/hs33-long-run.xlsx)
with three aggregate series. The earlier estimates use the Standard Statistical Return.
Validate the series IDs, property uses, units, time bands and month ends.
The total counts all measures for the requested month before filtering.
Missing or unreadable balances retain their series and a null value.
The fixture includes headers and three monthly observations. Source
and copyright owner © Reserve Bank of New Zealand.

Allow 20 to 35 days from month end to publication, including early
December releases for November data. Reject future releases and warn on those
over 45 days old. Exit codes are 2 for invalid input, 4 blocked, 5 network
failure and 6 for unverifiable workbooks.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
