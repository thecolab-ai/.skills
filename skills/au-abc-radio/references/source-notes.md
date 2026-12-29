# Source notes

- Primary owner: Australian Broadcasting Corporation
- Primary source: https://www.abc.net.au/sydney/station-epg
- Data licence: ABC terms of use, personal non-commercial use only.
- Declared outbound hosts: www.abc.net.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The ABC city station-epg pages use /core-next/api/schedule with service,
date, tz and ratio. Request the station time zone instead of the viewer's
system zone. Canberra uses Australia/Sydney. Check the returned station,
zone and each slot's local clock against its offset timestamp. No paging
or separate total. latest_data is the requested and checked guide date.
Gaps, overlaps and incomplete daily spans mark partial coverage. The
guide can leave out the items key if another block covers the period.

No audio, images, descriptions or streaming URLs. The fixture uses
trimmed response structure and sample labels without real presenters.
scripts/test_contract.py is offline. scripts/smoke_test.py checks a live
guide too. scripts/provenance.py supplies the common output envelopes.

[www.abc.net.au robots.txt](https://www.abc.net.au/robots.txt)
disallows all paths for named agents including ChatGPT-User, ClaudeBot,
GPTBot and Meta-ExternalAgent. Crawl delays are five seconds for Googlebot,
Googlebot-Image, Bingbot and Slurp, and two seconds for FlipboardProxy.
Check the rules for your agent before use.

An empty `formattedScheduleArray` for the requested station, zone and date exits 0 with `results: []`.
The four named time blocks also count as empty when all four explicitly list zero items. Incomplete empty guides exit 6.
