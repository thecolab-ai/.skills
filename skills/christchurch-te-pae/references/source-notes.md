# Source notes

- Primary owner: Te Pae Christchurch Convention Centre
- Primary source: https://www.tepae.co.nz/events.json
- Data licence: Te Pae copyright. No open licence identified.
- Declared outbound hosts: www.tepae.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Read the three category labels and IDs from /whats-on. The venue uses
/events.json?page=1&category=all for event cards and increments page
for Load More. Page size eight. Require an empty terminator, at most
ten populated pages. Reject duplicate title and start pairs, out-of-order
dates or a failed later request. Count unreadable cards, including missing links,
towards page size and report their titles or positions. No separate total,
update date or snapshot guarantee. Entries can change between requests.

Use the dates and external link from each card. Cross-check title with
the JSON field. The Michelangelo listing spanned Christmas Day while its
event page stated a closure. Never infer hours or admission from dates.
With `--hours`, fetch a single simple event path on the same host. Match the
document title and both dates, then require a printed Public Hours time
range in the Opening Times section. Only that section is returned.
Trimmed fixture uses the venue markup with substitute listing data.
See SKILL.md for terms.

An empty first page for a verified category exits 0. For the all-events
feed, visible event cards on /whats-on contradict an empty first page
and trigger exit 6. The unfiltered page cannot confirm individual categories.
