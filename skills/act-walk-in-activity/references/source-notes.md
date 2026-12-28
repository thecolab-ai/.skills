# Source notes

- Authentication: none
- Last verified: 2026-12-27

The ACT Government publishes [activity](https://www.data.act.gov.au/d/5yvp-n5nr) and [performance](https://www.data.act.gov.au/d/d5kk-wen7) for its [Health Service Data Dashboard](https://www.act.gov.au/open/act-health-service-data-dashboard/walk-in-centre-activity). The dashboard calls Dickson “Inner North (Dickson)”. See the [performance definitions](https://www.act.gov.au/open/act-health-service-data-dashboard/walk-in-centre-performance) for waits and outcomes. The fixture contains two locations from August 2026.

Each table uses a bounded Socrata download checked against count and latest row update. JSON includes both source URLs and totals by dataset ID, overall paging completeness and the number returned. Skipped rows across the full downloads and missing measures in the selection trigger a partial result. Conflicting duplicates are withheld. The CLI preserves the source's monthly and year to date figures without recomputing percentages.

If one table fails, verified measures from the other remain available with a warning and incomplete paging. Report the latest month and totals only for the available data. Without usable results, invalid or unpublished filters exit 2, missing time zone 3, blocked or rate limited 4, network failure 5 and unverifiable tables 6.

The ACT data portal’s robots.txt asks for one second between requests.

The empty fixture pairs the count and data replies for both datasets with `$where=1%3D0`. The portal omitted `max_updated_at` on both zero counts.
