# Source notes

- Primary owner: Australian Broadcasting Corporation
- Primary source: https://www.abc.net.au/listen/programs/abc-news-daily
- Data licence: ABC terms of use, personal non-commercial use only.
- Declared outbound hosts: www.abc.net.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read programCollectionPrepared from the program page's embedded JSON.
Check the canonical URL, collection path, offset and page size. Preserve
the order of the initial episode cards. Ignore the separate Latest Episode
button and individual segments. The collection total can include older
episodes beyond this page. No release frequency is assumed. The 90-day
flag is a local freshness check.

Cross-check card IDs against the content URI and episode path. Keep
encoded titles in links. The duration in the card media indicator is
in seconds and can be false when unavailable. The displayed time can
use a different offset from the timestamp in the card.

The fixture uses trimmed card structures with sample titles and IDs.
No episode content is bundled. Run scripts/test_contract.py offline and
scripts/smoke_test.py for live verification. scripts/provenance.py
provides the response envelopes.
