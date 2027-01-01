# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/yields-on-loans
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [file index](https://www.rbnz.govt.nz/statistics/series/data-file-index-page)
lists hb6.xlsx and hb7.xlsx. Each query downloads one workbook with all
months. Verify the table, group, series IDs, units, labels and continuous
month ends. Return values to the two decimal places used by RBNZ. Skip
missing, hidden or malformed rates and mark the answer partial.

RBNZ reports about five weeks after month end. Expect the latest month
to be two calendar months before the publication month and reject future
releases and warn on releases over 45 days old as a local freshness check. Fixtures
retain headers and the first and last observations from each workbook,
© Reserve Bank of New Zealand.

Invalid arguments and unavailable months exit 2, access refusals 4,
network failures 5 and unverifiable workbooks 6.

RBNZ robots.txt disallows all paths for named AI agents including Claude-User, ChatGPT-User, Google-Agent and Perplexity-User and training crawlers including GPTBot and ClaudeBot, and sets `Content-Signal: search=yes,ai-train=no,use=reference` for `User-agent: *`.
