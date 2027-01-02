# Source notes

- Primary owner: Department of Conservation
- Primary source: https://api.gbif.org/v1/dataset/a7944eb7-727a-4a1c-9c7d-208bc9e53cb7
- Declared outbound hosts: api.gbif.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Requests

- `GET /v1/occurrence/search` with `datasetKey=a7944eb7-727a-4a1c-9c7d-208bc9e53cb7`, `country=NZ` and `datasetName=NZ DOC: Tier1 Possum`, and `samplingProtocol` for one kind of device.
- `GET /v1/dataset/KEY` for the version, licence, DOI and citation.

## Findings on 2026-12-30

- Version 1.2, published 2026-10-07. The newest device night is 2026-04-18. DOC updates it yearly.
- GBIF holds 134,086 rows. 127,940 are for devices, the number DOC gives: 93,350 chewcard, 30,370 trap and 4,220 waxtag.
- **Unset devices.** DOC's status for them is "not applicable". GBIF cannot read that, files the row as `DETECTED` and adds the issue `OCCURRENCE_STATUS_UNPARSABLE`. In 2026 that is 162 of 222 "detected" rows. The totals here take them out by that issue, and each row is also checked against DOC's own remark.
- The parser read 6,151 live rows from all device types without a failure. All 1,843 marked rows said "Device not set" or "Device lost", and no other row did.
- **Site summaries are left out.** 3,073 rows summarise devices for each site and 3,073 more say whether possum pellets were found. For three sites in 2026 no device was set at all, yet the site summary says not detected. It cannot be told apart from a real absence.
- GBIF takes many seconds to answer far into a long list, so narrow by year and place rather than using a high `--offset`. It stops at record 100,000.
- GBIF stalled on every request sent with `nzfetch`'s full browser headers. The short set, `browser_headers=False`, works.

`scripts/gbif.py` and `scripts/doc_records.py` are the same files in each of this set of DOC skills.

## Terms and robots

The dataset declares CC BY 4.0, DOI 10.15468/rs2z69. GBIF's [citation guide](https://techdocs.gbif.org/en/data-use/citation) asks users to cite a DOI, and its [API guide](https://techdocs.gbif.org/en/openapi/) allows scripted queries and warns that rapid ones may be limited. `robots.txt` on the API host disallows only `/v1/image/unsafe` for general agents. GBIF's general terms page refuses automated reading, so its full text was not checked.
