# Source notes

- Primary owner: Essential Services Commission Victoria
- Primary source: https://www.esc.vic.gov.au/electricity-and-gas/prices-tariffs-and-benchmarks/victorian-default-offer
- Data licence: © Essential Services Commission. All rights reserved.
- Declared outbound hosts: www.esc.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The commission publishes domestic and small business flat and time-of-use
tables on one page. Require five zones in each and verify headings, GST
basis, usage units and controlled load footnotes before applying local
filters. The local time basis is specified in the commission's
[2026–27 determination](https://www.esc.vic.gov.au/sites/default/files/documents/Victorian%20Default%20Offer%202026-27%20Price%20Determination.pdf).
A changed table layout or time band requires review.

`meta.total` and `returned` count records before and after filtering.
`complete` confirms all four tables were read. No pagination.
`latest_data` is the published effective start date. Both July year
boundaries use AEST. The CLI rejects out-of-period tables.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for one live page from this directory. The fixture retains table structure
with synthetic prices. `scripts/provenance.py` provides JSON envelopes.
