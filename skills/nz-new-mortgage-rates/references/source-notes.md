# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-weighted-average-interest-rates
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the B30 workbook linked on the source page. Its Data sheet says
“standard” but the table description, NCFA series identifiers and RBNZ
background notes identify it as New Credit Flows survey data. B20 and B21
are the separate advertised series. B30 has a lag of 25 working days.
Expect the reference month two months before release, consecutive month
ends since April 2021 and no future publication. Warn after 45 days. Fail on a change
to the lag, identifiers, units, labels or term count. Round binary Excel
residue to published hundredths. The file lacks provisional flags.

The fixture selects first and last observations and series metadata.
© Reserve Bank of New Zealand, adapted under its
[terms](https://www.rbnz.govt.nz/about-our-site/terms-of-use). The offline
test reconstructs intervening calendar dates. Exit 2 for input, 4 for blocks
or throttling, 5 for other fetch errors and 6 for unverifiable data.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-new-mortgage-rates` and stay within
120 requests per hour across the site or any lower temporary limit.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
