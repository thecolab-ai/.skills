# Source notes

- Primary owner: AusCycling
- Primary source: https://auscycling.org.au/events
- Data licence: © AusCycling or third parties. Personal use only. Commercial use requires express written permission.
- Declared outbound hosts: auscycling.org.au, admin.platform.auscycling.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

A single GET requests Upcoming with the selected source filters. Verify
the dropdown values, page links and previous/next controls. The empty
pagination container also appears on short, single-page results. The site
returns an explicit no-results message for some out-of-range pages.

Both local and externally linked cards are list items. Descriptions can
contain newlines. Titles can repeat and tags can be absent, so preserve
the source order and avoid inferring tags from names. When a range shares
a year or month, use only the parts printed in that same range. Retain
reversed ranges as warnings. Page modification date is unknown.

The fixture uses reduced card markup with invented labels and dates.
No calendar dataset is bundled. The separate admin host serves the
linked terms PDF only.

An explicit empty first page exits 0. Out-of-range pages exit 2.
