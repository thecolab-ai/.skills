# Source notes

- Primary owner: Australian Broadcasting Corporation
- Primary source: https://music.abcradio.net.au/api/v1/plays/search.json?station=triplej&limit=25
- Data licence: ABC terms of use, personal non-commercial use only
- Declared outbound hosts: music.abcradio.net.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public ABC music plays endpoint accepts a station code and limit.
Use only offset zero. Verify the count, station on each play, descending
UTC times and unique play IDs. Read artist and title from the play summary.
Repeat performances can share titles and artists. Skip all copies of an
ambiguous play ID and report the affected positions. Search only verified play summaries on the returned page. A miss when records were skipped exits 6.

Prefer the play’s release metadata. When absent, the Unearthed page shows the first recording release, even when there are several. Label that fallback explicitly. Only list names from recording artists with a true `is_australian` flag. Missing optional metadata leaves the play intact.

No fixed refresh schedule is supplied. `latest_data` is the newest verified
play time. As a local freshness check, warn if that play is
over two hours old. This threshold does not describe an ABC service guarantee.
The feed has reported 10,000 results across stations, so its total cannot
establish an archive size.

The fixture uses the selected JSON fields with invented names, IDs and
times. No ABC tracks or programme material are bundled. Run
scripts/test_contract.py offline and scripts/smoke_test.py for a live check.
scripts/provenance.py supplies the common output envelopes.

A verified list with zero plays exits 0. Check the source before assuming there are none.
