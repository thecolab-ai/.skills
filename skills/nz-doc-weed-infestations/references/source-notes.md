# Source notes

- Primary owner: Department of Conservation
- Primary source: https://api.gbif.org/v1/dataset/81a36a1d-d504-4123-88c7-bb7f1fa2c123
- Declared outbound hosts: api.gbif.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Requests

- `GET /v1/occurrence/search` with `datasetKey=81a36a1d-d504-4123-88c7-bb7f1fa2c123` and `country=NZ`, for records and for counts by place, year, status and species.
- `GET /v1/species/match` and `/v1/species/search` turn a name into GBIF's key. Common names count only when the species is in this dataset.
- `GET /v1/dataset/KEY` for the version, licence, DOI and citation.

## Findings on 2026-12-30

- Version 1.4, published 2026-12-02: 11,296 records, 8,417 detected and 2,879 not detected. DOC updates it yearly.
- The parser read 2,696 records from all years without a failure.
- Measurements sit in the `MeasurementOrFact` extension, under full address keys. The area is always in m2.
- `locality` must match GBIF's spelling and case exactly, so names are matched here first against the list in use. There are over 1,000 places, which takes two requests.
- A page holds at most 300 records.
- GBIF stalled on every request sent with `nzfetch`'s full browser headers. The short set, `browser_headers=False`, works.

For a single word, a scientific name takes precedence if the dataset contains records under that taxon or its descendants. Otherwise the skill checks English or Māori names tagged by GBIF for species in the dataset, preferring exact matches to whole words. If neither reading has records, the scientific name still applies.

## Terms and robots

The dataset declares CC BY 4.0, DOI 10.15468/swdz2j. GBIF's [citation guide](https://techdocs.gbif.org/en/data-use/citation) asks users to cite a DOI, and its [API guide](https://techdocs.gbif.org/en/openapi/) allows scripted queries and warns that rapid ones may be limited. `robots.txt` on the API host disallows only `/v1/image/unsafe` for general agents. GBIF's general terms page refuses automated reading, so its full text was not checked.
