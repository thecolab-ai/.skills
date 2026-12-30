# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-special-interest-rates
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [file index](https://www.rbnz.govt.nz/statistics/series/data-file-index-page)
lists hb20.xlsx and hb21.xlsx. The leading encoded space in the B20
web page URL is intentional. Check Table Description, Data series IDs,
term labels and units. B20 has blank capped cells after November 2006
and blank 18-month cells before January 2017. Show these gaps explicitly.
The trimmed first and last workbook observations and headers are from
© Reserve Bank of New Zealand.

Both series have a five-working-day release lag. Require a continuous
sequence of month ends through the month before publication. Reject
future publication dates and warn on releases older than 45 days as a local
freshness check. The entire table is in one file without pagination.

Invalid input exits 2, access refusals 4, network failures 5 and an
unverifiable workbook 6. Report individual unexpected rate omissions
or invalid values as partial when other rates can be verified.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-advertised-mortgage-rates` and stay within
120 requests per hour across the site or any lower temporary limit.
