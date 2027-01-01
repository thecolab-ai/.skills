# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-residential-mortgage-lending-by-purpose
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [C33 workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c33/hc33.xlsx) contains all months in one download. The fixture retains the headings, release date and three months of figures. Source and copyright owner © Reserve Bank of New Zealand.

Table Description names C33 but also says “Borrower type”. Check the C33 code,
publisher, purpose headings, units and series IDs on Data. The two LVR count
totals end in BA and CA. The remaining series include a Z. The Bank defines
the count columns headed “borrowers” as numbers of committed loans.

The Bank states a lag of 18 working days. Local checks allow 18–40 calendar
days after month end and reject releases in the future and warn when over 45 days old.
Totals count rows for the selected month before filtering. No paging.
Invalid input exits 2, access refusals 4, network failures 5 and changed workbooks 6.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-mortgage-purpose` and stay within
120 requests per hour across the site or any lower temporary limit.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
