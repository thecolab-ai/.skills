# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-liabilities-deposits-by-size-value
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the monthly [S45 value](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s45/hs45.xlsx)
or [S46 account count](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s46/hs46.xlsx)
workbook. One download per call. The Bank normally publishes on the last
working day of the following month. Allow 18–38 days for holidays and reject
future releases and warn on releases older than 45 days.

Table Description gives the publication date. Match Data series IDs to
groups, balance bands and units, checking consecutive month ends.
The fixtures retain the relevant headers and two observations per series.
A missing or invalid observation yields a named gap. If no selected value
survives or the structure changes, exit 6. Invalid inputs return 2,
blocked or limited access 4 and network failures 5. No pagination.
Follow the attribution and request limits in SKILL.md.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-deposit-balances` and stay within
120 requests per hour across the site or any lower temporary limit.
