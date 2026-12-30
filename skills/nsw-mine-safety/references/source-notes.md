# Source notes

- Primary owner: NSW Resources Regulator
- Primary source: https://www.resources.nsw.gov.au/regulator-library
- Data licence: © State of New South Wales. CC BY 4.0 with exclusions.
- Declared outbound hosts: www.resources.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The regulator's safety alerts and bulletins page links to this Drupal
library. Query document_type_target_id 29 (Safety alert), 28 (Safety
bulletin) or 30 (Incident summary). Read the first listed year selector and
resolve requested years by their displayed option. Verify all selected
type, year, status and sort filters on every page. Pages start at zero
in the URL and one on screen. Check page numbers, stable page counts and
ten entries on each non-final page. No independent final row count is
provided. Suppress every copy of a repeated PDF and name skipped entries
by page, position and heading when readable. Keep those details even
when no verified entry matches. Match SA and SB numbers with or without
spaces and dashes. Preserve the published title and report the PDF
size label separately when present.

Use the visible publication date as printed, checked against the date
portion of the time element. latest_data is the newest matching
publication date. Neither a refresh schedule nor a library update date
is shown. Dates of publication need not correspond to incident dates.

The fixture keeps selectors and two abridged entries for October and
September 2026. scripts/test_contract.py replays them offline and
scripts/smoke_test.py reads the 2026 alerts live. The CLI retrieves
listing pages only. scripts/provenance.py supplies JSON envelopes.

On 26 December 2026 the public library returned the results panel and
empty pager in `empty.html` for `?document_type_target_id=29&display_date_value=1&page=0&keywords=zzqxnomatch38291`.
The fixture keeps the selected options and result markup only. The CLI
filters titles locally and rejects additional upstream filters. Only the
first page can establish an empty listing.
