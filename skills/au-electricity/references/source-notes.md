# AEMO dispatch report fields and coverage

- Primary source: https://nemweb.com.au/Reports/Current/DispatchIS_Reports/
- Authentication: none
- Outbound host: nemweb.com.au
- Last verified: 2026-12-23

- `meta.latest_data` is the five-minute interval **end** in NEM market time
  (AEST, UTC+10 year-round, even during local daylight saving). It can be a
  few minutes ahead of UTC retrieval time converted to AEST.
- `rrp_aud_per_mwh` is AEMO's regional reference price (PRICE.RRP) in AUD/MWh.
  Keep negative values and flag any market suspension or non-firm price.
  Dispatch reports can be revised. These figures do not describe retail bills.
- `total_demand_mw` is REGIONSUM.TOTALDEMAND in MW from the dispatch solution.
  It is distinct from metered household consumption.
- One directory and one ZIP, no pagination. `complete` means both tables cover
  all five regions before filtering. `total_regions` and `returned` give counts.
  The CLI rejects multiple runs, interventions, partial files and interval ends
  over ten minutes old or over five minutes ahead. Treat failures as unknown.
