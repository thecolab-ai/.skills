# Source notes

- Primary owner: ALDI Mobile (MEDION Australia Pty Ltd)
- Primary source: https://www.aldimobile.com.au/collections/mobile-plans
- Data licence: © ALDI Mobile/MEDION. Commercial use requires express written consent.
- Declared outbound hosts: www.aldimobile.com.au, m3.aldimobile.com.au (link only)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the initial public collection HTML in one GET. Ignore commented-out
allowances. Stop at the next category and check the visible cards against
the plan links, inclusion fields and Double Data table. The promotional
FAQ occurs twice. A changed offer or missing FAQ with marked plans can
cause a schema error. Never fill gaps from an earlier offer. Follow-up
product and summary links are returned only. Fixtures retain trimmed HTML
structure with invented plan details.

The international inclusions lists separate unlimited calls and SMS,
limited calls and SMS, and limited landline calls. Verify repeated lists
agree and match each card's two counts. Exclude roaming destinations.
When only roaming lists are present, keep the card counts without
destination names. Conflicting plan titles and product links fail the
lookup because even the price or plan type is uncertain.
`meta.total` includes identifiable skipped cards. `meta.returned` counts
verified matches. A request for an unverifiable card alone exits 6.

The m3.aldimobile.com.au robots.txt returned HTTP 403. The skill links to its summaries without fetching them.
