# Collection API

Authentication: none
Last verified: 2026-12-27

Only data.nma.gov.au is fetched. Links to collectionsearch.nma.gov.au are checked locally.

The [Museum's search documentation](https://github.com/NationalMuseumAustralia/Collection-API/wiki/Searching-the-API)
describes the text and media filters. Search responses have a total and
a relative next link. Direct ID lookups only have a data array. The CLI
checks IDs, object links, lengths and next offsets without following links.
A historic modification date is normal for catalogue records.

The [fixture source](https://data.nma.gov.au/object?text=bicycle&media=%2A&limit=1&offset=0)
was sampled on 23 December 2026. Only identifiers, measurements, rights,
dates and page information are retained with a placeholder title.

On 26 December 2026 the search for `zzzxqnomatch389274` returned an empty
data array, zero results and no links, both with and without the media filter.
The response is in `tests/fixtures/empty.json`. A verified empty lookup exits 0.
The source and retrieval time remain available even when no records are listed.
