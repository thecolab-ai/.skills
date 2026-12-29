# Source notes

- Primary owner: National Rugby League
- Primary source: https://www.nrl.com/ladder/
- Data licence: Personal non-commercial use only
- Declared outbound hosts: www.nrl.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the HTML-encoded q-data in the public ladder component. The positions
array provides the order. The CLI checks the three selected IDs because
the website may silently return a different round. No separate total or
publication timestamp is given. Validate played counts, per-club score differences, unique clubs and
balanced wins and losses (league-wide score difference can be non-zero
after published penalty adjustments). If an identifiable position fails
validation, preserve the array indices, report the skipped names or positions
and leave aggregate checks unverified. An unmatched club on a damaged ladder
exits 6. Full name aliases use the club profile paths and common Warriors
spellings. Women's tables may omit those paths.

The additional fields are strings from the same stats object. In 2025
round 1, form and streak could span several games despite one game played.
There is no live score, draw or finals lookup.

The fixture uses the numeric fields of one [2024 NRLW round 9](https://www.nrl.com/ladder/?competition=161&season=2024&round=9)
entry with a placeholder nickname. Tests build synthetic opponents.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live check.

An empty positions array is unverified and exits 6. Standings remain unknown.
