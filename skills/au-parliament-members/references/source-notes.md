# Source notes

- Primary owner: OpenAustralia Foundation
- Primary source: https://data.openaustralia.org.au/members/
- Data licence: CC BY-SA 2.5
- Declared outbound hosts: data.openaustralia.org.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The directory lists modification dates for `representatives.xml` and
`senators.xml` without a time zone. Allow one calendar day ahead of UTC
for local dates. Reject missing dates or dates further ahead. Warn when
the file is over 90 days old. No update interval is guaranteed. Reject
unexpected pagination, including numbered page links in the directory.

Keep rows with `towhy="still_in_office"` and `todate="9999-12-31"` together.
At verification there were 150 distinct House electorates and 76 senators,
12 per state and two each for the NT and ACT. A shortfall flags the whole
chamber as partial, even when the requested area has its expected count.
Warnings identify affected records by their one-based XML position and
division when available. Keep an otherwise usable entry with an unknown
reason. Skip unreadable records, unknown Senate areas and repeated rows.
Reject malformed XML, rosters with no usable entries, conflicting IDs,
duplicate House electorates and excess seat counts. Recheck coverage if
seats are redistributed.

The XML fixture retains field names and a party change date. Names, IDs
and party labels have been replaced. Tests generate the remaining seats.
OpenAustralia Foundation, CC BY-SA 2.5. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live.

No match with skipped rows or a Senate division missing entirely exits 6. Representation remains unknown.
