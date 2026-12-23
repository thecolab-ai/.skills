# Queensland Long Paddock

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.longpaddock.qld.gov.au/drought/drought-declarations/

The [map index](https://www.longpaddock.qld.gov.au/data/drought-latest.json)
supplies the date and expected PDF size. Read the corresponding monthly
declaration summary and the shire listing on the second page of the linked
two-page report. This parser supports the current compressed text layout
only. It checks both columns, dates, full and partial totals and the
partial-area key before filtering. The index must be at most 35 days old
(a local check) and the summary date must match the listing.

There is no pagination beyond the PDF. Metadata totals cover the complete
listing, with `returned` counting selected rows. Unknown names fail with
code 2, access blocks with 4, network failures with 5 and changed layouts,
empty listings or stale data with 6. JSON uses `scripts/provenance.py`.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for a live check. The fixtures are trimmed text runs from the
[1 December 2026 report](https://data.longpaddock.qld.gov.au/Drought/2026/20261201.pdf)
and [summary](https://www.longpaddock.qld.gov.au/drought/declaration/2026/12/01.json).
© State of Queensland, CC BY 4.0. Tests wrap the runs in a synthetic PDF fragment.
