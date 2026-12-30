# Source notes

- Primary owner: Muffin Break New Zealand
- Primary source: https://muffinbreak.co.nz/wp-json/store-locator/v1/store/
- Data licence: Copyright Muffin Break New Zealand. No open licence identified
- Declared outbound hosts: muffinbreak.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public Find A Store map uses one JSON array. Check every store URL
against the store sitemap before filtering, excluding its directory root.
On verification 33 pages matched, with three empty phone fields. The feed
mixes string and numeric coordinates. Address text can differ from the
linked page, so return each line of the map listing separately.

There is no paging. meta.listed counts all map entries and meta.total
counts matches. Skip malformed entries, all entries sharing a branch URL
and those without a valid matching sitemap date. Duplicate entries cannot
account for a missing branch. Missing directory entries can stop a lookup. The optional
single-store detail request checks the canonical URL and branch heading,
then reads streetAddress and telephone from the published page. Modification dates refer to pages, with no
known update schedule. The site claims copyright. Fixtures retain trimmed
field structure with sample stores, pins and phone.

An empty directory or a sitemap without branch pages exits 6. A filter miss exits 2 on complete data and 6 if any stores were skipped.
