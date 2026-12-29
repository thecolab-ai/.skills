# Sources

Authentication: none

Last verified: 2026-12-27

One unauthenticated GET per lookup, no pagination. No browser, form
submission or payment. Validate the entire berth schedule before filtering.
The listed count includes skipped rows. Invalid rates and conflicting
lengths are reported by table, position and printed label. A table with no
verified rates fails the lookup.

- [Gulf Harbour Marina](https://gulfharbourmarina.co.nz/rates/) publishes
  two HTML tables between Marina Berth Rental and Drystack Rental. The
  weather widget and other service dates are unrelated to the berth prices.
- [Bayswater Marina](https://www.bayswater.co.nz/berths/berth-rental) embeds
  table, header and row markers in rich text. Power is a separate two-row
  conditions table. It contributes no rows to the berth total. Include the
  insurance and EWoF deadlines printed below the rates as well as the arrival
  notice above them. No form interaction is needed. No separate
  website reuse terms were located.

Fixtures retain shortened page structure and use generated lengths and
prices. Exit 2 indicates unknown marina, table or arguments, 4 blocked or
rate limited, 5 unavailable and 6 changed, incomplete or future schedule.
Offline checks are in `scripts/test_contract.py`. The smoke test reads a
fixture and one live schedule.
