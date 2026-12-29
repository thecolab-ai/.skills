# Source notes

- Primary owner: Triple R Broadcasters Ltd
- Primary source: https://www.rrr.org.au/events
- Data licence: No open licence identified.
- Declared outbound hosts: www.rrr.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET /events?date=YYYY-MM-DD and use the exact /events/slug link from a
matching card for detail. Require the date echoed in the calendar input,
matching card body and event metadata counts, distinct slugs and a verified
pager when present. Reject unexpected next links even on empty pages.
Count every card for pagination, including those skipped for unreadable
headings, links or metadata. Apply calendar filters locally across all pages.
A conflicting date or a page with no readable cards fails the
lookup. For exactly 40 cards without a pager,
check that page two echoes the date and explicitly reports no matches.
Only count pages with listings. An empty first page needs the same dated
no-results message to distinguish no match from a broken response.
On verification 28 November had 40 cards followed by seven. The last was
IS THAT GARAGE? VOL. 23. Listings can change between requests.

Calendar labels can be styled differently for RRR Presents. A venue may
be omitted, including for exhibitions. Keep the date range as printed.
Single-day cards and When labels can include the year. Check any printed
year against the requested date. For ranges, expand abbreviated calendar
dates and require both endpoints to match When. Check Where against the listing
when present. No advertised refresh interval.
The fixture trims three Gig Guide cards and two timing sidebars
to factual listing fields. No descriptions, images or external links.
