# Splash Planet, Hastings

- Primary source: https://www.splashplanet.co.nz/hours
- Declared outbound hosts: www.splashplanet.co.nz
- Authentication: none
- Last verified: 2026-12-27

Both pages use a single Silverstripe content area. The CLI reports a total of
periods or sections and checks the end marker and absence of pagination.
Neither page supplies an update date. No booking portal is accessed.

- `/hours` puts multiple date ranges in one paragraph and prints the year in the
  last February notice. Use that year to check weekdays and continuity across
  New Year. `latest_data` is the final published range with that year. The ISO dates use the same validated calendar. Expired seasons, gaps and
  conflicting dates fail. An unreadable time range omits that period with a warning.
- `/plan-your-day/ride-restrictions` prints multiple roles for the same ride.
  Preserve line breaks and exceptions. Return the closing heading and queue notice, excluding promotional
  text. A malformed height or weight line is identified in the partial result.
  Keep a combined limit and its individual limit on the same line or omit both. Check hours separately for day-specific exceptions.

The fixtures keep trimmed markup and factual examples with shortened wording.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks
with Python 3. JSON errors use the envelope in `scripts/provenance.py`. Exit 2
means invalid input, 4 blocked or rate limited, 5 network failure and 6 changed,
incomplete or expired data.
