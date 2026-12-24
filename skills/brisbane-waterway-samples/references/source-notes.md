# Enterococci reporting rounds

- Source: https://data.brisbane.qld.gov.au/explore/dataset/waterway-health-recreational-enterococci-monitoring-results/
- Authentication: none
- Last verified: 2026-12-23

The [council metadata CSV](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/waterway-health-recreational-enterococci-monitoring-results/attachments/waterway_health_recreational_enterococci_monitoring_results_metadata_csv)
defines NT as not tested. No classification or risk threshold is applied.
Read one ordered page with an extra row to check the oldest requested
date is complete. Require each recent date to have the same 11 site IDs
and names. Earlier historic locations can differ. The lookahead row is
excluded. paging_finished applies to the selected window only.

latest_data is the date of the latest reporting round, even for an
untested site. A future round or latest round over 60 days old triggers
a client freshness check. Reject unknown qualifiers and malformed points.
The fixture is a two-round extract with lookahead from Brisbane City
Council (CC BY 4.0).

Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live round. Bad filters exit 2, access refusals 4, network failures 5
and stale or incomplete responses 6.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
