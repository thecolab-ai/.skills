# Source notes

- Primary owner: DigitalNZ, National Library of New Zealand (Department of Internal Affairs)
- Primary source: https://digitalnz.org/
- Data licence: DigitalNZ API terms; non-commercial by default, record descriptions only
- Declared outbound hosts: api.digitalnz.org (requests); digitalnz.org and paperspast.natlib.govt.nz are links only
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22

## Endpoints

- `GET https://api.digitalnz.org/records.json` - `text`, `and[field][]`, `without[field][]`, `and[year]=[1890 TO 1899]`, `per_page` (up to 100), `page` (up to 100 without a key), `fields`, `sort`, `direction`, `facets`, `facets_per_page` (up to 350), `facets_page`
- `GET https://api.digitalnz.org/records/{id}.json`

## Traps

- Filter values must match exactly, including capitals and macrons. A wrong name returns 200 with zero results, so the CLI looks the name up in the facet list first. That costs one extra call per name.
- `collection_title` cannot be filtered. Newspaper titles are in the `collection` field.
- `rights` can be null while `copyright` or `usage` is set; all three are returned.
- `source_url` comes as http and is changed to https.
- 19 overseas or international partners (Trove, Europeana, DPLA and others) are left out unless `--include-overseas` is given.
- `updated_at` is when DigitalNZ last refreshed the record, not the date of the item.
- Papers Past blocks automated reading, so its pages are linked, never fetched.
