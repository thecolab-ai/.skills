# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-and-existing-residential-mortgage-lending-by-payment-type
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the complete unpaged [C32 workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c32/hc32.xlsx).
Source and copyright owner © Reserve Bank of New Zealand. See the terms
and automated access limits linked in SKILL.md. The Bank states a lag of
18 working days. Check for 18 to 38 calendar days after the latest month
end and warn on releases over 45 days old. Use the latest scheduled
quarter end for existing loans. Never fill gaps from an earlier period.

Verify publisher, title, dates, consecutive months, labels, units and IDs.
Totals count measures, including any unknowns, in the chosen period.
The fixture retains headings and four observation rows. Invalid inputs
exit 2, access refusals 4, network failures 5 and an unrecognised
workbook or entirely missing selection 6.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-interest-only-mortgages` and stay within
120 requests per hour across the site or any lower temporary limit.
