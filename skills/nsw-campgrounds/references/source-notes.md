# Source notes

- Primary owner: NSW National Parks and Wildlife Service
- Primary source: https://www.nationalparks.nsw.gov.au/sitemap.xml
- Data licence: CC BY 4.0 with exceptions, personal non-commercial site use
- Declared outbound hosts: www.nationalparks.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One XML urlset, restricted to single-segment campground paths. Reject sitemap indexes. Only fetch details
for a listed slug and match its og:url. Parse the captioned table, keeping
labels and text together, including headers without a scope attribute.
Pages such as 1st Bay lack a table and Postmans lacks a park subtitle.
Both give partial results. The overview gives location context even without
a subtitle. On pages without a table, retain the introductory paragraphs
before Nearby, excluding booking controls and unrelated listings. A malformed or unrecognised table gives an error.
The sitemap is a list of published URLs and does not establish that all
campsites in NSW have a page.

Checked the two Pebbly Beach paths, [Main campground](https://www.nationalparks.nsw.gov.au/camping-and-accommodation/campgrounds/main-campground)
in Mungo National Park and The Basin campground in Ku-ring-gai Chase National Park.
Fixtures trim and reformat three URLs and two table rows. © State of New
South Wales (DCCEEW), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Terms](https://www.nationalparks.nsw.gov.au/terms-of-use) limit site use
to personal non-commercial purposes.

A section landing page alone cannot confirm a working directory. Search and details exit 6 if no individual entries are present. Unknown slugs in a verified, complete section exit 2.

A missing location, invalid path, unreadable timestamp or repeated URL
is reported in the skip count. Conflicting copies are all excluded.
The section must still contain verifiable individual entries.
