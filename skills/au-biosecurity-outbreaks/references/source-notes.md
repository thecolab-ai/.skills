# Outbreak index source

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.outbreak.gov.au/current-outbreaks

Read the single national results page and compare every listing with the
published results count before applying local filters. Fail on unexpected
pagination, repeated links or unrecognised tags. This avoids relying on
state query parameters that may return an unfiltered page.

Each entry has an Updated label. Check its displayed date against the
publisher's timestamp with offset. Use the calendar date shown and apply a
local 90-day age flag based on Canberra time (Australia/Sydney including
daylight saving). The flag says nothing about whether a response is over.
`meta.latest_data` is the newest listing date across the index. The page
footer has a separate date. Bulletin edits and detection dates are unknown.
Retrieval timestamps are UTC.

The fixture trims the department's index to three entries, removes their
descriptive text and adjusts the count (Commonwealth of Australia, Outbreak,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
live. The CLI uses scripts/provenance.py. Input errors exit 2, missing
timezone data 3, blocked requests 4, network failures 5 and schema errors 6.
