# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/STTM/int651_v1_ex_ante_market_price_rpt_1.csv
- Data licence: AEMO copyright permissions with attribution
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [STTM report specification, section 5.4.1](https://www.aemo.com.au/-/media/files/gas/sttm/policies/sttm-reports-specifications-v190.pdf)
describes the daily INT651 file. Read the one CSV without paging and require
all three hubs from five days before the report date through the day after.
`meta.total` counts all rows, `returned` counts matches and `complete` confirms
full coverage before local filtering. The CLI rejects future report times and
reports older than 26 hours. A missing or delayed schedule means unknown.

`ex_ante_aud_per_gj` is the report's ex_ante_market_price, including any
administered price as published. `administered_price_period` and
`cap_applied` use Y and N. The former may not reflect an administered state
declared after publication. The cap, when specified, is in AUD/GJ.

Run `python3 scripts/test_contract.py` from the skill folder offline and
`python3 scripts/smoke_test.py` for one live report. The CLI uses
`scripts/provenance.py` to format JSON.
