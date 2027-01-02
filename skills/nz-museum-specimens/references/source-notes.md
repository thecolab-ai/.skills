# Source notes

- Primary owner: Global Biodiversity Information Facility
- Primary source: https://api.gbif.org/v1/occurrence/search
- Declared outbound hosts: api.gbif.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Requests

- `GET /v1/species/match` and `/v1/species/search` turn a name into GBIF's key for it.
- `GET /v1/occurrence/search` with `institutionKey`, `publishingOrg`, `basisOfRecord=PRESERVED_SPECIMEN` and one of `taxonKey`, `catalogNumber` or `typeStatus`.
- `GET /v1/dataset/KEY` gives each collection's title, DOI, licence and citation.

| Museum | institutionKey | publishingOrg |
|---|---|---|
| Te Papa | 2749cf1e-60d9-4b03-9c71-3763632b8f78 | afae4f45-b85e-4a0e-9d93-f30f044e8140 |
| Auckland Museum | 0436dd49-160f-4a02-9df1-cdcfe3aab497 | 32e82a64-c9b4-4b2f-9fbd-d446309b973f |

## Findings on 2026-12-30

- Te Papa: 529,809 specimens in 3 datasets. Auckland Museum: 591,519 in 4.
- Other publishers, mainly Tropicos, list 318 more records of specimens at the two museums. Their catalogue numbers are their own and not the museum's, so the publisher filter leaves them out.
- `typeStatus` is case-sensitive. `HOLOTYPE` finds nothing and `Holotype` works, so the kind is matched against the values in use.
- A page holds at most 300 records, and GBIF stops at record 100,000.
- GBIF stalled on every request sent with `nzfetch`'s full browser headers. The short set, `browser_headers=False`, works.
- Some specimens are filed oddly because GBIF could not match the museum's name. Neither museum has a record under tuatara (*Sphenodon*).

For a tied scientific name, the skill checks exact common names and then looks for exact species matches with specimens in the selected museums. Multiple scientific keys can be included for the same binomial in one family.

Common names must carry GBIF's English (`eng`) or Māori (`mri`) tag. If exact names span genera, the selected collections must narrow the candidates to one genus. For an empty genus search, a word in a longer name must end the name before any parenthetical explanation, as in “Tree wētā” or “Mōhua (Yellowhead)”. Several such species must share a known order. Conflicting readings give an ambiguity error with scientific names to try.

## Terms and robots

All seven datasets declare CC BY 4.0. GBIF's [citation guide](https://techdocs.gbif.org/en/data-use/citation) asks users to cite a DOI, and its [API guide](https://techdocs.gbif.org/en/openapi/) allows scripted queries and warns that rapid ones may be limited. `robots.txt` on the API host disallows only `/v1/image/unsafe` for general agents. GBIF's general terms page refuses automated reading, so its full text was not checked.
