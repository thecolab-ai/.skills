# Source notes

- Primary owner: Australian Competition and Consumer Commission
- Primary source: https://www.accc.gov.au/public-registers/infringement-notices-register
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.accc.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public register lists only recent entries. Its View all link opens
[browse public registers](https://www.accc.gov.au/public-registers/browse-public-registers?f%5B0%5D=type%3Aacccgov_infringement_notice)
with the infringement facet. The search uses that same facet and the query
field. Check the echoed search and register filter, displayed start and end,
total and card count. The source pages start at zero and contain up to 20
results. The CLI starts at one. Skip unreadable cards and repeated links
after the first valid occurrence. If no card on a populated page can be
verified, fail the request.

A detail request accepts only the entry slug and verifies the canonical
URL. The notice number field may contain several comma-separated numbers.
Preserve this text and the cited section exactly apart from whitespace.
The site publishes no fixed refresh interval.

Confirmed zero searches succeed. Invalid input, unknown entries and pages past the end exit 2. Blocks including
HTTP 429 exit 4, network failures 5 and unexpected pages 6. The fixture
keeps trimmed corporate entries and search cards. Based on ACCC data
© Commonwealth of Australia, CC BY 4.0 with the exceptions in SKILL.md.

ACCC robots.txt disallows faceted searches. Check permission before using them.
