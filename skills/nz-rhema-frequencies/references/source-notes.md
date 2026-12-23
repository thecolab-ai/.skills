# Source notes

- Primary owner: Rhema Media
- Primary source: https://www.rhema.co.nz/frequencies
- Data licence: Copyright Rhema Media, no reuse licence identified
- Declared outbound hosts: www.rhema.co.nz, www.lifefm.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Life FM also publishes https://www.lifefm.co.nz/frequencies. Use the
server-rendered region lists for Life FM and the station cards for Radio
Rhema. Keep the low-power indicator from the frequency itself. Both pages
are undated with unknown update schedules, so latest_data is omitted.
Fixtures retain selected factual labels and minimal surrounding markup.

Run scripts/test_contract.py offline and scripts/smoke_test.py live.
JSON uses error_envelope. Exit 2 indicates invalid input or no match,
4 blocking or rate limits, 5 unavailability and 6 changed or incomplete
markup. Neither page publishes an independent total.
