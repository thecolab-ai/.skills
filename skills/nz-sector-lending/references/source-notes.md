# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/registered-banks-and-non-bank-lending-institutions-sector-lending
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the monthly [C5 workbook](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/c/c5/hc5.xlsx).
Check Table Description for its publication date. Publication normally
falls on the last working day of the following month. Allow 18–38 days
for the lag and reject future releases and warn on releases older than 45 days.

Match Data series IDs with their headings and units. Require contiguous
month ends from December 1990. The fixture retains relevant headers and
four months spanning different coverage. Report blanks and unreadable
observations as null with series IDs. If no selected value can be read or
the workbook structure changes, exit 6. Invalid inputs return 2, blocked
or limited access 4 and network failures 5. No pagination. Observe the
attribution and access limits in SKILL.md.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
Use the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-sector-lending` and stay within
120 requests per hour across the site or any lower temporary limit.
