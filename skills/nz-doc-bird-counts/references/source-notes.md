# Source notes

- Primary owner: Department of Conservation
- Primary source: https://api.gbif.org/v1/dataset/a4c15391-5442-4baa-9bd6-c4d016810a49
- Declared outbound hosts: api.gbif.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Requests

- `GET /v1/occurrence/search` with `datasetKey=a4c15391-5442-4baa-9bd6-c4d016810a49`, `country=NZ` and `datasetName=NZ DOC: Tier1 Bird 5min Count`.
- `GET /v1/species/match` and `/v1/species/search` turn a name into GBIF's key. Common names count only when the species is in this dataset.
- `GET /v1/dataset/KEY` for the version, licence, DOI and citation.

## Findings on 2026-12-30

- Version 1.1, published 2026-12-14. The newest count is 2026-04-18. DOC updates it yearly.
- GBIF holds 98,924 rows. 71,838 are for a station, the number DOC gives. The other 27,086 are named "Aggregate" and repeat the counts for each site, with no remarks. They are left out so that nothing is counted twice.
- GBIF marks a row `NOT_DETECTED` both when a count found nothing and when the station was not measured. The two are told apart by `eventRemarks` ("station not measured: Y") and `organismQuantity` (0 only for a real count).
- The parser read 3,571 live rows from nine years. Each `NOT_DETECTED` row was one of the two kinds: 376 had a count of 0 and 751 were not measured. So `stations_not_measured` is GBIF's total less the zeros.
- DOC's "No species recorded" reaches GBIF as a row without a name.
- Seen, heard and distance counts, and the weather, sit in the `MeasurementOrFact` extension under full address keys. An empty value means not published.
- `locality` must match GBIF's spelling and case exactly, so names are matched here first against the list in use.
- GBIF stalled on every request sent with `nzfetch`'s full browser headers. The short set, `browser_headers=False`, works.

For a single word, a scientific name takes precedence if the dataset contains records under that taxon or its descendants. Otherwise the skill checks English or Māori names tagged by GBIF for species in the dataset, preferring exact matches to whole words. If neither reading has records, the scientific name still applies.

## Terms and robots

The dataset declares CC BY 4.0, DOI 10.15468/ymrkzu. GBIF's [citation guide](https://techdocs.gbif.org/en/data-use/citation) asks users to cite a DOI, and its [API guide](https://techdocs.gbif.org/en/openapi/) allows scripted queries and warns that rapid ones may be limited. `robots.txt` on the API host disallows only `/v1/image/unsafe` for general agents. GBIF's general terms page refuses automated reading, so its full text was not checked.
