# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-summary-income-statement-and-related-ratios
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [S20 workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s20/hs20.xlsx)
contains all quarters. Source and copyright owner © Reserve Bank of New Zealand.
The fixture retains headings, release date and three quarterly observations.
Verify units, series IDs, headings and consecutive quarter ends. Use the
annualisation and local incorporation qualifications in the Bank's series
descriptions. Keep source numbers as decimal strings.

The Bank publishes about two months after quarter end. As local checks,
allow 40–90 calendar days from quarter end to publication, reject future
publications and warn on releases older than 110 days. No paging.
Totals count the selected quarter's measures before filtering.
Invalid input exits 2, access refusals 4, network failures 5 and changed
workbooks 6.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-bank-profits` and stay within
120 requests per hour across the site or any lower temporary limit.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
