# Source notes

- Primary owner: TESSCO South Canterbury Ltd
- Primary source: https://www.temukasales.co.nz/sales
- Data licence: No open licence identified
- Declared outbound hosts: www.temukasales.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET returns dated articles with no published total or pagination on inspection. Each title has a time element. Match the ISO date to the displayed date, and take timings only from visible body text. The 16 March 2027 heifer listing uses midnight in markup while its note says the time is unconfirmed. The fixture keeps three articles with shortened whitespace and omits the surrounding navigation. The robots exclusion for /boss/ does not cover /sales.

Compare dates in Pacific/Auckland. An entirely past schedule carries a warning. The optional detail URL is the published same-site link, never fetched or derived from the date. Duplicate IDs, detected pagination or a changed calendar shape fail with exit 6. An unreadable article is skipped by ID. The date range covers readable records only. A filter miss with skipped articles fails with exit 6. Unlisted or invalid inputs exit 2, blocked requests 4 and network failures 5. There is no independent publication timestamp to detect stale future listings.

An intact empty schedule returns no sales. A missing or unreadable schedule exits 6.
