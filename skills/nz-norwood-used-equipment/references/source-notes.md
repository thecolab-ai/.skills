# Source notes

- Primary owner: Norwood
- Primary source: https://www.norwood.co.nz/used-equipment/
- Data licence: Unknown. All rights reserved.
- Declared outbound hosts: www.norwood.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One HTML request per page plus one to resolve filter IDs when needed.
Check selected filters, result count and current page against displayed
cards. If a link repeats on the same page, skip all its occurrences
and report their positions. A verified zero-result search exits 0 and reports that availability is unknown. Unverifiable structure exits 6.
No detail pages, enquiry forms or calculations.

The fixture uses trimmed catalogue markup and illustrative listings.
scripts/test_contract.py runs offline. scripts/smoke_test.py checks a
live page too. scripts/provenance.py supplies the JSON envelopes.
