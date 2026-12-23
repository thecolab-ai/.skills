# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-past-hour-counts-per-minute/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

## Reading the City's Explore v2.1 API

Each dataset has a `/api/explore/v2.1/catalog/datasets/{dataset_id}/records` endpoint.
All three list CC BY 4.0. No API key or cookies are used.

- [Sensor locations](https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-sensor-locations/)
  lists names, movement directions and coordinates. Follow offsets in location ID order
  with 100 records per request. Refuse changes in total, duplicate IDs, truncated
  pages or more than 1,000 sensors. The metadata URL points to the first page.
- [Counts per hour](https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-monthly-counts-per-hour/)
  uses the location ID and local date together. An explicit zero is a reading.
  The newest returned hour label is recorded in `latest_data`.
- [Past hour](https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-past-hour-counts-per-minute/)
  can include older data despite the title. Apply the UTC window upstream and verify
  the returned timestamps against Melbourne wall time. The newest returned minute
  is `latest_data`. The City flags possible duplicates at 67, 68 and 69 and says
  sensors can omit minutes with no movement. Missing readings can also reflect outages.

The counts commands require the whole filtered result in one page.
No matching records or invalid input exits 2, missing timezone data 3, access
blocks 4, network failures 5 and schema or completeness failures 6.
`scripts/provenance.py` supplies the output format. Run `scripts/test_contract.py`
offline or `scripts/smoke_test.py` to include a live directory read. The fixture
contains trimmed City of Melbourne records retrieved 23 December 2026.
