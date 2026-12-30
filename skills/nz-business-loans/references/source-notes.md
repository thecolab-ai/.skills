# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-business-size
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use one monthly workbook per call, with the automated user agent and
request limits in SKILL.md. The Bank supplies [S35](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s35/hs35.xlsx),
[S36](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s36/hs36.xlsx)
and [S51](https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/l-s/s51/hs51.xlsx)
as separate files without paging. The fixtures adapt Reserve Bank material
and retain the header rows, definitions, and first and last observations.

Check the Table Description publication date against the NZ date. Reject
future releases, gaps in month ends or a
publication lag outside 18–38 days. Warn after 45 days. Match the Data headers to Series
Definitions by ID. Include notes on growth rates, investment property
and confidential breakdowns. Return named gaps for hidden or damaged
columns, Excel errors and missing figures. If no selected value can be
verified or the workbook changes structure, exit 6.

Invalid filters and unavailable months exit 2, access refusals and rate
limits 4, and other network failures 5. No login or private account data.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
