# Source notes

- Primary owner: GVI Electric
- Primary source: https://www.gvielectric.kiwi/vehicles
- Data licence: Unknown. Copyright Genuine Vehicle Imports Electric.
- Declared outbound hosts: www.gvielectric.kiwi
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the public gallery sequentially. Check ranges, pagination, totals
and duplicate IDs. Check that both links agree and the short photo label
starts the visible heading. Filter the full heading locally because site keyword searches include unrelated titles.
Use only the displayed cash price, excluding finance. Keep the vehicle-save
text separate. Fuel comes from the field after transmission in the specs.
With a fuel filter, report cards without a verified fuel label as skipped.
Skip every copy of a repeated ID within one page. Repeated IDs across pages can indicate
broken pagination and still fail the search.
No vehicle detail pages, logins or enquiry forms.

The fixture uses trimmed gallery markup with illustrative records.
scripts/test_contract.py checks fixtures offline. scripts/smoke_test.py
also reads page one. scripts/provenance.py supplies the common envelopes.

Only the explicit no-results panel on page one can confirm an empty catalogue. A zero range alone, conflicting rows or a missing later page exits 6.

The empty.html fixture retains the no-results panel from /vehicles?Text=zzqxwv89137. The CLI reads the full catalogue and rejects a redirect to a filtered search.
