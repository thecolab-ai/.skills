# International airline city pairs

- Authentication: none
- Last verified: 2026-12-23

Check the [resource metadata](https://data.gov.au/data/api/3/action/resource_show?id=ebcafd83-9514-4f72-a995-fe7ee90cb9da)
for the download URL and byte count. The CSV's Month column switches between
abbreviated month labels and Excel day numbers. Both must match Year and
Month_num. The CLI validates the selected month's published totals.

BITRE's [notes](https://data.gov.au/data/dataset/d9fbffaa-836f-4f52-80e8-324249ff269f/resource/2f1fed56-47da-4e1f-9582-51b2252cf9d3/download/citypairsnotes.txt)
describe partial mail reporting, codeshares, estimates for Vietnam Airlines,
gaps for Air Vanuatu and the earlier Qantas network definition. Hub traffic
may include passengers continuing on a different flight number.

Fixture credit: Bureau of Infrastructure and Transport Research Economics,
Australia, [International Airlines - Traffic by city pairs](https://data.gov.au/data/dataset/international-airlines-traffic-by-city-pairs),
sourced on 23 December 2026 under CC BY 3.0 Australia. Selected rows only,
line endings normalised. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for one live query with Python 3.
