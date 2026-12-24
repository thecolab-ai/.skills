# Workshop source notes

- Authentication: none
- Last verified: 2026-12-23

[99 Bikes NZ](https://www.99bikes.co.nz/pages/repairs) publishes one HTML
page. Request the NZ market and verify the currency. The first table uses
accessible icon labels for package inclusions and lists Club add-ons below
the matrix. The second covers e-scooters. The final table groups individual
repairs by category and distinguishes With Service from Club. Preserve
disclaimers and the differing e-bike prices. Exclude booking forms, first
tune-up eligibility and dated gift-card offers outside those tables.

The workshop tables have no effective date or guaranteed update schedule.
Fetch on demand. Changed headers, missing tables or unexpected pagination
fail. Unreadable price rows and feature rows are named and skipped. A
missing feature in a partial response means unknown.

[Terms](https://www.99bikes.co.nz/policies/terms-of-service) cover visitors
and purchases. No open licence found. The fixture retains a small selection of factual rates
and inclusion labels with synthetic markup. No site graphics or descriptions.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
live list. JSON envelopes use `scripts/provenance.py`.

Robots.txt excludes certain sorted and filtered collection URLs but allows the workshop page.
