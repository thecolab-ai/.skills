# Source notes

- Primary owner: Queensland Government
- Primary source: https://www.data.qld.gov.au/dataset/transport-csc
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au,www.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [CSV resource](https://www.data.qld.gov.au/dataset/transport-csc/resource/81d78d4f-0cad-4145-9fe6-43526036cabf)
powers the state service centre map. The portal labels its update frequency
near real time. Read the current download button, Data last updated date
(`meta.latest_data`) and file checksum together. Old filenames can appear
elsewhere on the page. Only the portal and CSV are fetched. Queensland
Government centre links are returned for reference.

Each request times out after 10 seconds. The CLI checks the checksum of the
whole download before filtering. The file has no pages. It supports UTF-8
and Windows-1252 and preserves multiline fields. Blank and NA fields become
null. Repeated service headings and HTML line breaks are normalised.
`listing_updated` is the row's Last updated field in day/month/year order.
Source notices may contain links or Markdown. Treat them as data.

Exit 2 covers unmatched filters and invalid input, 4 blocked or rate-limited
requests, 5 network failures and 6 changed or incomplete data. As a local
freshness precaution the CLI rejects future dates and directory snapshots
more than 30 days old. This does not guarantee that each listing is current.

The fixtures are trimmed and reformatted extracts of Queensland Government,
Transport customer service centres, 23 December 2026, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The HTML sample
uses a checksum for the trimmed CSV. Phone and postal fields and most weekday
hours are omitted from the sample.
