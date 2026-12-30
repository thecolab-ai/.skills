# Source notes

- Authentication: none
- Last verified: 2026-12-27
- Source owner: Black Cat Cruises
- Primary source: https://www.blackcat.co.nz/islands/quail-island-adventures/
- Ripapa: https://www.blackcat.co.nz/islands/ripapa-island/
- Access: one public HTML page per island on www.blackcat.co.nz

The CLI reads the named pricing panel and its two lists. It also reads
the departure and wharf parking FAQs, Quail's crossing time from Tour
Highlights and Ripapa's introduction and trip duration FAQ. Optional
details are omitted when not identified. `scripts/provenance.py` supplies the
JSON envelope. `meta.total` counts panels, `fare_count` counts fare rows
and `paging_complete` refers only to the unpaged panel. `latest_data` is
the page's dateModified with its original offset. This does not establish
a fare effective date. `operating_dates` repeats Ripapa dates in ISO form.
Malformed fares, Quail departures with unreadable times, invalid Ripapa
dates and unverified extra sailings are listed in `meta.skipped`.
Regular times are checked separately from seasonal and date-specific
extras. An invalid extra leaves the regular times intact. Duplicate
passenger categories or an unreadable regular Ripapa schedule fail the lookup.

Unknown island names exit 2. Access refusals and rate limits exit 4,
network failures 5 and inconsistent panels 6. Reject future revisions. Warn on revisions over 366 days old or Ripapa schedules with no remaining dates in New Zealand.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a
bounded live check with Python 3. Fixtures reduce the public fare and
departure markup and shorten notices and FAQ wording.
