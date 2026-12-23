# BITRE domestic passenger traffic

- Primary source: https://data.gov.au/data/dataset/domestic-airlines-top-routes-and-totals
- Authentication: none
- Last verified: 2026-12-23

Use the Top Routes and Industry Totals CSV resources. Check each URL and
byte count against CKAN resource metadata. Compare Month against Year and
Month_num throughout and check all figures for the chosen period.
The catalogue resource labelled Notes on using this data served a cargo
CSV at verification. No interpretation of the zeros is assumed.

The fixtures include the duplicated Adelaide/Hobart row from November 2025
and a Cairns/Sydney observation above 100% load. Conflicting rows fail.
Fixture credit: Bureau of Infrastructure and Transport Research Economics,
Australia, Domestic Airlines - Top Routes and Totals, sourced on 23 December
2026 from the catalogue above under CC BY 3.0 Australia. Selected rows only,
line endings normalised. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for a single live city-pair lookup using Python 3.
