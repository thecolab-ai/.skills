# Source notes

- Primary owner: Adelaide Fringe
- Primary source: https://adelaidefringe.com.au/fringetix/venues
- Data licence: © Adelaide Fringe. No open licence identified.
- Declared outbound hosts: adelaidefringe.com.au, frg-assets-production.s3.ap-southeast-2.amazonaws.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27
The sitemap redirects to the festival storage host. Only this request
allows that host. Bound compressed and expanded bytes, check timestamps
and reject index paging. Warn if the newest match is over 366 days old or the festival dates have passed.
No guaranteed refresh interval. No ticketing filters or sessions used.

Check the canonical URL, festival period in the title and published headings
under Venue accessibility information. Some venues omit the address or
one or more of the six usual headings. Preserve all paragraphs including
conditions about staff or ramps. Grace Emily Hotel shows a Tick with a
negative drop-off statement. Findon Hotel has five additional photo
entries. The fixture trims the public Adelaide Gaol entry and sitemap
to the fields needed for offline checks. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live venue check.

Some access photos have alt text with directions. Read that text in the
accordion without fetching the images. Keep it separate from the icon
and note for the same topic. Reject both copies of a duplicated written
topic and identify malformed items by heading or position.

A sitemap without venue links exits 6. A filter miss on a populated index exits 2.
