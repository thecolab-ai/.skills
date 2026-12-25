# Source notes

- Primary owner: ACT Government, City and Environment
- Primary source: https://www.data.act.gov.au/d/i6ry-8hhd
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the [public Socrata resource](https://www.data.act.gov.au/resource/i6ry-8hhd.json).
Fetch counts and the latest portal edit, wait one second, then request the
selected columns in licence number and portal row ID order. Require the total,
locality counts and latest edit to match, with a 2,000-row cap and one overflow
sentinel. Flag snapshots over 72 hours old to allow two missed daily updates.
A portal row ID is unique. The licence number can repeat.

The CSV matched all nine selected fields across 836 rows at verification.
There were 834 distinct numbers, 41 missing suburbs and 268 rows with past
expiry dates. The fixture retains four business entries, including both rows
for Bar Outro. No licensees or addresses are fetched. The
[metadata](https://www.data.act.gov.au/api/views/i6ry-8hhd.json) credits City
and Environment and specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The ACT data portal’s robots.txt asks for one second between requests.
