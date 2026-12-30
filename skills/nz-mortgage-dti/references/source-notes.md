# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-lending-by-debt-to-income-dti-purpose-use
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [monthly workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c40/hc40.xlsx)
on the C40 page supplies the publication date on Table Description and
month-end dates on Data. Allow 18–38 calendar days for the usual 18 working
day publication lag and reject future releases and warn on releases older than 45 days.

Match row 5 series IDs to group, band and unit before using a value.
The fixture retains headings and the first and latest observations.
No pagination. One unreadable observation yields a null and a named gap.
An empty selection of values, incomplete month sequence or changed schema
returns 6. Invalid inputs return 2, blocked or limited access 4 and other
network errors 5. Follow the attribution and request limits in SKILL.md.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-mortgage-dti` and stay within
120 requests per hour across the site or any lower temporary limit.
