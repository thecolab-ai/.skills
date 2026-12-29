# Enterococci reporting rounds

- Source: https://data.brisbane.qld.gov.au/explore/dataset/waterway-health-recreational-enterococci-monitoring-results/
- Authentication: none
- Last verified: 2026-12-27

The [council metadata CSV](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/waterway-health-recreational-enterococci-monitoring-results/attachments/waterway_health_recreational_enterococci_monitoring_results_metadata_csv)
defines NT as not tested. No classification or risk threshold is applied.
Read one ordered page with an extra row to check the oldest requested
date is complete. Check the 11 ordered site positions per date and consistent names.
Skip isolated invalid samples and name them by site and round. A split round,
duplicate site, bad boundary or unverifiable selection still fails.
Earlier locations can differ. The lookahead row is excluded.
paging_finished applies to the selected window only.

latest_data is the date of the latest reporting round, even for an
untested site. Reject future rounds and warn when the latest round is over 60 days old.
The council geolocation field supplies the longitude and latitude.
Unknown qualifiers and invalid points count as skipped samples.
If the point is absent, keep the reading with null coordinates unless the
request uses a bounding box or GeoJSON. Resolve site names and location
phrases before excluding unreadable measurements from matches.
The fixture is a two-round extract with lookahead from Brisbane City
Council (CC BY 4.0).

Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live round. Bad filters exit 2, access refusals 4, network failures 5
and incomplete responses 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

Only a confirmed zero count with an empty results array establishes an empty archive.
