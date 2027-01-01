# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-balances
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Fetch one official C12 XLSX per command using RBNZ's automated agent format.
Validate the published date and scope in Table Description, the identifiers
and units in Data, and every month-end date. The last observation precedes
the publication month by one month for month-end and two for daily averages.
A changed lag or a release older than 45 days requires review. The workbook
does not identify provisional values. All adjustments and percentage
changes come directly from the workbook. With `--all-measures`, check
columns C–E, I and L–N at month end, or C–E, G–I and K–M for daily averages.
Use each row's `available_from` to distinguish a series that had yet to
start from an unexpected gap.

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
`RBNZ-Automated-Agent/TheColab/nz-credit-card-balances` and stay within
120 requests per hour across the site or any lower temporary limit.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
