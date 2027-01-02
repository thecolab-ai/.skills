# Source notes

- Primary owner: Department of Conservation
- Primary source: https://api.gbif.org/v1/dataset/1d46cc3e-31a2-40b6-bdaf-db20c4ab2967
- Declared outbound hosts: api.gbif.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Requests

- `GET /v1/occurrence/search` with `country=NZ` and one `datasetKey`:

| Dataset | datasetKey | DOI | Records | Version |
|---|---|---|---|---|
| Ungulates | 1d46cc3e-31a2-40b6-bdaf-db20c4ab2967 | 10.15468/hsem2r | 3,071 | 1.3, published 2026-12-02 |
| Rabbits and hares | beb6ce54-e5f7-4451-8950-ea74a8340ea3 | 10.15468/pp9ejh | 12,284 | 1.5, published 2026-12-02 |

- `GET /v1/dataset/KEY` for the version, licence, DOI and citation.

## Findings on 2026-12-30

- The newest survey in both is 2026-04-18. The dataset descriptions say February 2026 and give other record totals, so use the live figures.
- The parser read 1,200 ungulate rows and 1,800 rabbit and hare rows from all years without a failure.
- Of the ungulate rows, 879 had pellets and plot numbers, 295 had plot numbers and no pellets, and 26 had neither. DOC's own record for those 26 is also bare: it says "absent" and gives no reason.
- No rabbit or hare row by the 1 m method had any numbers.
- GBIF's species key for the European hare is 7952072 and for the European rabbit 2436940. Each row's own species is checked against the animal asked for.
- GBIF files the ungulate rows under Mammalia, because DOC reports them as one group.
- Measurements sit in the `MeasurementOrFact` extension, under full address keys.
- GBIF stalled on every request sent with `nzfetch`'s full browser headers. The short set, `browser_headers=False`, works.

`scripts/gbif.py` and `scripts/doc_records.py` are the same files in each of this set of DOC skills.

## Terms and robots

Both datasets declare CC BY 4.0. GBIF's [citation guide](https://techdocs.gbif.org/en/data-use/citation) asks users to cite a DOI, and its [API guide](https://techdocs.gbif.org/en/openapi/) allows scripted queries and warns that rapid ones may be limited. `robots.txt` on the API host disallows only `/v1/image/unsafe` for general agents. GBIF's general terms page refuses automated reading, so its full text was not checked.
