# Source notes

- Primary owner: Australian National University
- Primary source: https://auswaterquality.org/interactive-dashboard
- Data licence: Non-commercial use subject to acknowledgement, citation and disclaimer conditions.
- Declared outbound hosts: auswaterquality.org
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The CLI reads the dashboard parameter catalogue for units and the state scatter
chart for statistics. It requests all location types and filters locally.
The chart has no paging or independent total. Completeness refers only to the
returned array. There is no claim of state-wide coverage. The separate community
chart can show zeros where the state response omits a statistic.

Sodium and iron use the aesthetic group. Keep chart fields avg_operating,
spls and spls_frq distinct from avg and spls_original. Never infer one
from another. Reject both sides of duplicate IDs. Flag individual malformed
observations and retain verified matches. Invalid optional statistics are
identified in skipped[].fields. A conflicting year or state invalidates
the whole chart. Accept a missing message only for nonempty charts, as in
the older fixture. Reject an unexpected message even with observations.

The fixture uses the trimmed chart structure with invented communities and
values to avoid bundling restricted data. Run `python3 scripts/test_contract.py`
offline and `python3 scripts/smoke_test.py` for one live lookup. JSON responses
use `scripts/provenance.py`. Bad input or no coverage exits 2, blocked access 4,
network failure 5 and unexpected data 6.

A verified empty listing exits 0. No observations listed. Coverage and water quality are unknown.

The empty.json fixture is the [NSW hardness chart for 1900](https://auswaterquality.org/api/adwr/scatter-chart?year=1900&state=NSW&locationType=All&parameter=Hardness) returned on 26 December 2026. Require the chart success message and an empty array.
