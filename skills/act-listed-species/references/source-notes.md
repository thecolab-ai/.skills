# ACT Nature Conservation Act Listed Species

- Primary source: https://www.data.act.gov.au/d/yh5m-n9q2
- Authentication: none
- Last verified: 2026-12-27
- API: https://www.data.act.gov.au/resource/yh5m-n9q2.json
- Licence: [CC BY 3.0 AU](https://creativecommons.org/licenses/by/3.0/au/), ACT Government, Office of Nature Conservation. The fixture selects four entries. Ngunnawal names © Winanggaay Ngunnawal Language Aboriginal Corporation.

The combined dataset points to the [threatened](https://www.legislation.act.gov.au/ni/2026-452/) and [protected](https://www.legislation.act.gov.au/ni/2026-451/) instruments as of verification. Coverage is the combined open data export only. Updates are ad hoc. Report age and flag snapshots over 365 days old as a local caution.

On 26 December 2026 both public requests with the additional filter
`$where=1%3D0` returned HTTP 200. The aggregate omitted the null timestamp
(`empty-summary.json`) and the data array was empty (`empty-rows.json`).
Both replies are required for an empty dataset. The parser also accepts
the previous explicit null form of the maximum timestamp with zero rows.

Compare count and latest update with a single bounded page after the one-second robots delay. Reject over 2,000 entries or mixed timestamps. Report unreadable rows, missing list-specific details and both sides of a duplicate ID plus listed name as skipped. Name any empty list only when the aggregate and rows agree and all entries were readable. Keep published DD/MM/YYYY dates as calendar dates. The presence flag lacks a clear numeric legend and is omitted.

On 11 November 2026 the snapshot contained 78 TNSL and 586 PNSL rows. Checked examples against the resource CSV, including both names for taxon 2145 and the 14 April 2023 Gang-gang Cockatoo entry. Six endangered bird entries include two with the same listed name.

The [published CSV](https://www.data.act.gov.au/resource/yh5m-n9q2.csv) distinguishes category, subcategory and taxonomic family. On 27 December 2026 the Orchid subcategory contained 181 entries. The Orchidaceae family contained 182, including one classified as Wildflower or Herb. The name filter also searches the published Ngunnawal field. Several entries can share a name.

An omitted family or subcategory is unknown. Keep the entry for other lookups and skip it when filtering on the missing field. Treat an explicitly blank label as damaged. Check duplicate keys even if one copy lacks other required details.
