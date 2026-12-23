# Source notes

- Primary owner: Power and Water Corporation
- Primary source: https://www.powerwater.com.au/customers/outages
- Data licence: Private use only. See https://www.powerwater.com.au/disclaimer
- Declared outbound hosts: www.powerwater.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public outage page loads one list before browser filtering. Its display rules accept unresolved planned work through the scheduled end and upcoming work through a rolling 14-day horizon. The CLI interprets both Unix timestamps and offset-free Darwin dates. The page's daily update window is 6 am to 10 pm ACST. An individual notice has a schedule but no confirmed publication or revision time.

The street and impact fields contain encoded HTML. Preserve the source grouping within each notice. Do not assign addresses to specific suburbs within a grouped result. A missing list, changed window, malformed card or no eligible notices fails closed. The separate planned works page can show a different window.

The fixture uses the observed markup with synthetic data. Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py` for a single live request.
