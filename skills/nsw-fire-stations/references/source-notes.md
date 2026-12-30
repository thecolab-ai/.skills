# Source notes

- Primary owner: Fire and Rescue NSW
- Primary source: https://www.fire.nsw.gov.au/feeds/stations-georss.php
- Data licence: Crown copyright, personal, in-house or non-commercial reproduction with attribution
- Declared outbound hosts: www.fire.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

[Open Data](https://www.fire.nsw.gov.au/about-us/publications/open-data)
links to the GeoRSS feed. Read the [Station Index](https://www.fire.nsw.gov.au/contact/contact-details/locations/station-index)
and feed once each. Both were unpaginated with 335 unique station numbers.
Require matching row counts and join only on unique station numbers with
matching normalised names. Report damaged or unmatched feed entries by title
and skip them. This cannot detect simultaneous omissions. A roster label describes the index
classification only. The GeoRSS pubDate observed on verification was
28 January 2026 with offset +1200. Warn on dates more than 366 days old.
Reject future feed dates and skip items with a different issue time. FRNSW gives no
refresh guarantee. Fixtures preserve field shapes with fictional stations
due to [Crown copyright restrictions](https://www.fire.nsw.gov.au/website-documents/copyright).
