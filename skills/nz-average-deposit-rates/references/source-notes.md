# Source notes

- Primary owner: Reserve Bank of New Zealand
- Primary source: https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-interest-bearing-term-deposit-interest-rate
- Data licence: Copyright Reserve Bank of New Zealand
- Declared outbound hosts: www.rbnz.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [file index](https://www.rbnz.govt.nz/statistics/series/data-file-index-page) lists hb25.xlsx, hb26.xlsx and hb27.xlsx. Table Description gives the publication date. Data gives series identifiers and month-end observations in percent per annum. Category is the term or bonus treatment where applicable. Cash PIE has no subcategory.

The Bank states a five-working-day release lag. Require the previous calendar month relative to publication and a continuous sequence of month ends. Reject future releases and warn on releases older than 45 days as a local freshness safeguard. Allow floating point representation noise at two decimal places. Skip missing or invalid rates by series ID. Reject a month without usable rates. No paging.

Invalid product or month exits 2, access blocks 4, network failures 5 and invalid workbooks 6. JSON errors have empty results. Fixtures retain headings, release dates and two observations from each workbook. Source and copyright owner © Reserve Bank of New Zealand.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
