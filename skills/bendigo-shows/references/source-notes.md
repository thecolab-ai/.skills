# Source notes

- Primary owner: Bendigo Venues & Events, City of Greater Bendigo
- Primary source: https://www.bendigoregion.com.au/arts-culture-theatres/whats-on
- Data licence: © Bendigo Venues & Events. No open licence found.
- Declared outbound hosts: www.bendigoregion.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

GET one public What's On page. Only a verified empty first page can
trigger a second GET with alternative punctuation or accents. Drupal's
page parameter starts at 0.
Check the returned search term, active page and adjacent links. The
verified page size is 16. Require both displayed versions of the date
to agree. For exhibitions use the displayed days, not the underlying
machine timestamps as session times. A single day is its own end date.

The venue can be plain text inside an inactive link. Return the event
or exhibition detail URL from the title and any local venue page from
the location. Do not follow booking links.
The site publishes no fixed update cadence. The sample preserves the card
structure with invented content to avoid redistributing protected listings.

A verified first page with no shows, including a keyword search, exits 0.

The empty.html fixture is trimmed from the [first page for Zzxqvbotany](https://www.bendigoregion.com.au/arts-culture-theatres/whats-on?keywords=Zzxqvbotany) on 26 December 2026. Check both paragraphs and the echoed keyword.

On the same date [page six](https://www.bendigoregion.com.au/arts-culture-theatres/whats-on?page=5)
had 15 listings. [Page seven](https://www.bendigoregion.com.au/arts-culture-theatres/whats-on?page=6)
showed both no-match paragraphs with page six still active and no next link.
After checking the previous link and last page, return exit 2 for this case.
